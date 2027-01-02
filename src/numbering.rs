use std::{
    collections::{BTreeMap, BTreeSet},
    ops::RangeInclusive,
};

use crate::model::Session;

/// Session numbers that no file has, between two numbers that exist.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Gap {
    pub client: String,
    pub missing: RangeInclusive<u32>,
}

/// Finds the files that share their client and session number with another file.
pub fn find_duplicates(sessions: &BTreeSet<Session>) -> BTreeSet<Session> {
    let mut by_number: BTreeMap<_, Vec<&Session>> = BTreeMap::new();
    for session in sessions {
        by_number.entry((&session.client, session.number)).or_default().push(session);
    }
    by_number.into_values().filter(|files| files.len() > 1).flatten().cloned().collect()
}

/// Finds skipped session numbers. A client may start at any number.
pub fn find_gaps(sessions: &BTreeSet<Session>) -> Vec<Gap> {
    let numbers: BTreeSet<_> = sessions.iter().map(|session| (&session.client, session.number.get())).collect();
    let pairs = numbers.iter().zip(numbers.iter().skip(1));
    pairs
        .filter(|((client, number), (next_client, next_number))| client == next_client && next_number - number > 1)
        .map(|((client, number), (_, next_number))| Gap {
            client: client.to_string(),
            missing: number + 1..=next_number - 1,
        })
        .collect()
}

#[cfg(test)]
mod tests {
    use chrono::NaiveDate;

    use super::*;

    fn build_sessions(parts: &[(&str, u32, &str)]) -> BTreeSet<Session> {
        let build = |&(client, number, file_name): &(&str, u32, &str)| Session {
            date: NaiveDate::from_ymd_opt(2026, 9, 14).unwrap(),
            client: client.to_owned(),
            number: number.try_into().unwrap(),
            file_name: file_name.to_owned(),
        };
        parts.iter().map(build).collect()
    }

    #[test]
    fn finds_files_with_the_same_client_and_number() {
        let sessions = build_sessions(&[("K", 5, "a"), ("K", 5, "b"), ("K", 6, "c"), ("L", 5, "d")]);
        assert_eq!(find_duplicates(&sessions), build_sessions(&[("K", 5, "a"), ("K", 5, "b")]));
    }

    #[test]
    fn finds_skipped_numbers_within_each_client() {
        let sessions =
            build_sessions(&[("K", 4, "a"), ("K", 6, "b"), ("K", 7, "c"), ("K", u32::MAX, "d"), ("L", 12, "e")]);
        let gaps = [5..=5, 8..=u32::MAX - 1].map(|missing| Gap { client: "K".to_owned(), missing });
        assert_eq!(find_gaps(&sessions), gaps);
    }
}
