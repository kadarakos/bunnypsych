use std::num::NonZeroU32;

use chrono::NaiveDate;
use regex::Regex;
use serde::{Deserialize, Serialize};

use crate::model::Session;

pub const DEFAULT_PATTERN: &str = "{client}-{session}-{day}-{month}-{year}";

const FIELDS: [(&str, &str); 5] = [
    ("{year}", r"(?<year>[0-9]{4}|[0-9]{2})"),
    ("{month}", r"(?<month>[0-9]{1,2})"),
    ("{day}", r"(?<day>[0-9]{1,2})"),
    ("{client}", r"(?<client>[\p{L}\p{N}]+)"),
    ("{session}", r"(?<session>[0-9]+)"),
];

/// How the user names their notes files, such as `{client}-{session}-{day}-{month}-{year}`.
///
/// The extension is left out. `*` stands for any text, and a two-digit year means 20xx.
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(try_from = "String", into = "String")]
pub struct FileNamePattern {
    text: String,
    regex: Regex,
}

impl FileNamePattern {
    /// Reads the session that a notes file stands for.
    ///
    /// # Errors
    ///
    /// Says why the file isn't a session.
    pub fn parse_session(&self, file_name: &str) -> Result<Session, SkipReason> {
        let stem = file_name.rsplit_once('.').map_or(file_name, |(stem, _extension)| stem);
        let fields = self.regex.captures(stem).ok_or(SkipReason::DoesNotFit)?;
        let parse_number = |field: &str| fields[field].parse::<u16>().map_err(|_| SkipReason::NoSuchDate);
        let century = if fields["year"].len() == 2 { 2000 } else { 0 };
        let (year, month, day) = (century + parse_number("year")?, parse_number("month")?, parse_number("day")?);
        let date = NaiveDate::from_ymd_opt(year.into(), month.into(), day.into()).ok_or(SkipReason::NoSuchDate)?;
        let number: NonZeroU32 = fields["session"].parse().map_err(|_| SkipReason::NoSuchSessionNumber)?;
        Ok(Session { date, client: fields["client"].to_owned(), number, file_name: file_name.to_owned() })
    }
}

/// Why a file isn't a session.
#[derive(Debug, Clone, Copy, PartialEq, Eq, thiserror::Error)]
pub enum SkipReason {
    #[error("the name doesn't fit the pattern")]
    DoesNotFit,
    #[error("the date in the name doesn't exist")]
    NoSuchDate,
    #[error("the session number in the name is zero or too high")]
    NoSuchSessionNumber,
}

impl TryFrom<String> for FileNamePattern {
    type Error = PatternError;

    fn try_from(text: String) -> Result<Self, PatternError> {
        let mut regex = regex::escape(&text).replace(r"\*", ".*?");
        // Both can have any length, so `K25` could be session 5 with K2 or session 25 with K.
        if ["}{client}", "{client}{", "}{session}", "{session}{", "}*{"].iter().any(|unclear| text.contains(unclear)) {
            return Err(PatternError::MissingSeparator);
        }
        let has_adjacent_fields = text.contains("}{");
        for (field, group) in FIELDS {
            if text.matches(field).count() != 1 {
                return Err(PatternError::FieldCount(field));
            }
            // Without a separator, `2026111` could be 11 January or 1 November.
            let group = if has_adjacent_fields { group.replace("{1,2}", "{2}") } else { group.to_owned() };
            regex = regex.replace(&regex::escape(field), &group);
        }
        if regex.contains(r"\{") || regex.contains(r"\}") {
            return Err(PatternError::UnknownField);
        }
        let regex = Regex::new(&format!("^{regex}$")).map_err(|_| PatternError::TooLong)?;
        Ok(Self { text, regex })
    }
}

impl From<FileNamePattern> for String {
    fn from(pattern: FileNamePattern) -> Self {
        pattern.text
    }
}

#[derive(Debug, Clone, PartialEq, Eq, thiserror::Error)]
pub enum PatternError {
    #[error("the pattern must contain {0} exactly once")]
    FieldCount(&'static str),
    #[error("the pattern can only use {{year}}, {{month}}, {{day}}, {{client}} and {{session}} in curly brackets")]
    UnknownField,
    #[error("the pattern needs a separator, such as -, on both sides of the client and the session, and around *")]
    MissingSeparator,
    #[error("the pattern is too long")]
    TooLong,
}

#[cfg(test)]
mod tests {
    use proptest::prelude::*;

    use super::*;

    fn build_pattern(text: &str) -> Result<FileNamePattern, PatternError> {
        text.to_owned().try_into()
    }

    fn parse(pattern: &str, file_name: &str) -> Result<(String, u32, String), SkipReason> {
        let session = build_pattern(pattern).unwrap().parse_session(file_name)?;
        Ok((session.client, session.number.get(), session.date.to_string()))
    }

    #[test]
    fn reads_sessions_in_the_users_format() {
        for (pattern, file_name, client) in [
            (DEFAULT_PATTERN, "K-5-04-09-26.md", "K"),
            (DEFAULT_PATTERN, "Kata2-05-4-9-2026.docx", "Kata2"),
            ("{year}{month}{day} {client} {session}", "20260904 K 5.txt", "K"),
            ("{day}{month}{year} {client}#{session}", "040926 Á#5.txt", "Á"),
            ("{year}. {month}. {day}. {client} {session}*", "2026. 09. 04. K 5 about sleep.md", "K"),
            ("{client} *{session} *{day}.{month}.{year}", "K session 5 on 4.9.2026.md", "K"),
        ] {
            let expected = Ok((client.to_owned(), 5, "2026-09-04".to_owned()));
            assert_eq!(parse(pattern, file_name), expected, "{pattern} on {file_name}");
        }
    }

    #[test]
    fn says_why_it_skips_a_file() {
        for (file_name, reason) in [
            ("", SkipReason::DoesNotFit),
            ("shopping.md", SkipReason::DoesNotFit),
            ("K-14-09-26.md", SkipReason::DoesNotFit),
            ("K-5-14-09-26 copy.md", SkipReason::DoesNotFit),
            ("K-5-30-02-26.md", SkipReason::NoSuchDate),
            ("K-5-01-13-26.md", SkipReason::NoSuchDate),
            ("K-0-14-09-26.md", SkipReason::NoSuchSessionNumber),
            ("K-99999999999-14-09-26.md", SkipReason::NoSuchSessionNumber),
        ] {
            assert_eq!(parse(DEFAULT_PATTERN, file_name), Err(reason), "{file_name}");
        }
    }

    #[test]
    fn skips_ambiguous_dates() {
        assert_eq!(parse("{year}{month}{day} {client} {session}", "2026111 K 5.md"), Err(SkipReason::DoesNotFit));
    }

    #[test]
    fn rejects_unusable_patterns() {
        for (pattern, error) in [
            ("{client}-{day}-{month}-{year}", PatternError::FieldCount("{session}")),
            ("{client}-{client}-{session}-{day}-{month}-{year}", PatternError::FieldCount("{client}")),
            ("{client}-{session}-{day}-{month}-{year}-{room}", PatternError::UnknownField),
            ("{client}{session}-{day}-{month}-{year}", PatternError::MissingSeparator),
            ("{client}-{session}{day}{month}{year}", PatternError::MissingSeparator),
            ("{client}-{session}*{day}-{month}-{year}", PatternError::MissingSeparator),
        ] {
            assert_eq!(build_pattern(pattern).unwrap_err(), error, "{pattern}");
        }
    }

    #[test]
    fn saves_as_plain_text() {
        let json = serde_json::to_string(DEFAULT_PATTERN).unwrap();
        let pattern: FileNamePattern = serde_json::from_str(&json).unwrap();
        assert_eq!(serde_json::to_string(&pattern).unwrap(), json);
        assert!(serde_json::from_str::<FileNamePattern>(r#""{client}""#).is_err());
    }

    proptest! {
        #[test]
        fn reads_back_every_session(
            days in 0..36_525_u64, client in r"[\p{L}\p{N}]{1,8}", number in 1..=u32::MAX,
        ) {
            let date = NaiveDate::from_ymd_opt(2000, 1, 1).unwrap() + chrono::Days::new(days);
            for (pattern, date_format) in [
                (DEFAULT_PATTERN, "%d-%m-%y"),
                ("{client}-{session}-{day}.{month}.{year}", "%-d.%-m.%Y"),
                ("{client}-{session}-{year}{month}{day}", "%Y%m%d"),
                ("{client}-{session}-{day}{month}{year}", "%d%m%y"),
            ] {
                let file_name = format!("{client}-{number}-{}.md", date.format(date_format));
                prop_assert_eq!(parse(pattern, &file_name), Ok((client.clone(), number, date.to_string())));
            }
        }
    }
}
