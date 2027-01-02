//! The things BunnyPsych works with. Nothing here touches the disk or the database.

use std::{fmt, path::PathBuf, str::FromStr};

use chrono::NaiveDate;
use serde::{Deserialize, Serialize};

// --- Sessions -----------------------------------------------------------------------------------

/// The short name that stands for a client in file names: `K`, or `K2` when `K` is taken.
///
/// The text inside is private, so the only way to get a key is to parse one. Every `ClientKey` is therefore valid.
#[derive(Debug, Clone, PartialEq, Eq, Hash, PartialOrd, Ord)]
pub struct ClientKey(String);

impl FromStr for ClientKey {
    type Err = ParseError;

    /// Accepts one capital letter from A to Z, optionally followed by digits.
    fn from_str(text: &str) -> Result<Self, ParseError> {
        let mut characters = text.chars();
        let valid = characters.next().is_some_and(|first| first.is_ascii_uppercase())
            && characters.all(|rest| rest.is_ascii_digit());
        if valid { Ok(Self(text.to_owned())) } else { Err(ParseError::ClientKey(text.to_owned())) }
    }
}

impl fmt::Display for ClientKey {
    fn fmt(&self, formatter: &mut fmt::Formatter) -> fmt::Result {
        formatter.write_str(&self.0)
    }
}

/// One session, known entirely from the name of its notes file.
#[derive(Debug, Clone, PartialEq, Eq, Hash, PartialOrd, Ord)]
pub struct Session {
    pub date: NaiveDate,
    pub client: ClientKey,
    /// 1 for the client's first session that day, 2 for the second, and so on.
    pub number: u8,
}

impl Session {
    /// Reads a session from a file name such as `2026-09-14_K.md` or `2026-09-14_K_2.md`.
    pub fn from_file_name(file_name: &str) -> Result<Self, ParseError> {
        let invalid = || ParseError::FileName(file_name.to_owned());
        let stem = file_name.rsplit_once('.').map_or(file_name, |(stem, _extension)| stem);
        let parts: Vec<&str> = stem.split('_').collect();
        let (date, client, number) = match parts.as_slice() {
            [date, client] => (date, client, 1),
            [date, client, number] => (date, client, number.parse().map_err(|_| invalid())?),
            _ => return Err(invalid()),
        };
        let session = Self { date: date.parse().map_err(|_| invalid())?, client: client.parse()?, number };
        // Writing the session back must give the same name. This rejects spellings like `2026-9-14_K` and `_K_0`.
        if session.number > 0 && session.to_string() == stem { Ok(session) } else { Err(invalid()) }
    }
}

/// Writes the file name without its extension.
impl fmt::Display for Session {
    fn fmt(&self, formatter: &mut fmt::Formatter) -> fmt::Result {
        write!(formatter, "{}_{}", self.date, self.client)?;
        match self.number {
            1 => Ok(()),
            number => write!(formatter, "_{number}"),
        }
    }
}

/// Why a piece of text could not be understood.
#[derive(Debug, Clone, PartialEq, Eq, thiserror::Error)]
pub enum ParseError {
    #[error("`{0}` is not a client key: use one capital letter A-Z, then digits if needed, like K or K2")]
    ClientKey(String),
    #[error("`{0}` is not a session file name: use date_client, like 2026-09-14_K.md or 2026-09-14_K_2.md")]
    FileName(String),
}

// --- People and settings ------------------------------------------------------------------------

/// An amount in cents. Whole numbers keep the sums exact.
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Serialize, Deserialize)]
pub struct Money(pub u32);

impl fmt::Display for Money {
    fn fmt(&self, formatter: &mut fmt::Formatter) -> fmt::Result {
        write!(formatter, "{}.{:02}", self.0 / 100, self.0 % 100)
    }
}

/// The details an invoice shows for either side.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Party {
    pub name: String,
    pub address: String,
    pub email: String,
    pub tax_id: Option<String>,
}

/// What a client key looks up.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Client {
    pub key: ClientKey,
    pub party: Party,
    /// The price of one session.
    pub rate: Money,
}

/// The practice that sends the invoices.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Practice {
    pub party: Party,
    pub iban: String,
    /// Three-letter code, such as EUR.
    pub currency: String,
    /// What each invoice line says, such as "Psychotherapy session".
    pub service: String,
    /// Why the invoice has no VAT.
    pub tax_note: String,
}

/// Everything the user sets up once.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Settings {
    pub practice: Practice,
    pub notes_folder: PathBuf,
    /// Where the PDFs and email drafts go.
    pub output_folder: PathBuf,
    /// Days from the issue date until payment is due.
    pub payment_days: u16,
}

// --- Invoices -----------------------------------------------------------------------------------

/// One invoice. It keeps its own copy of names and prices, so later changes to a client don't affect it.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Invoice {
    /// Year and position within it, such as `2026-0001`.
    pub number: String,
    pub client: ClientKey,
    pub seller: Practice,
    pub buyer: Party,
    pub issued_on: NaiveDate,
    pub due_on: NaiveDate,
    pub lines: Vec<InvoiceLine>,
    pub status: InvoiceStatus,
    pub email: Email,
}

impl Invoice {
    /// Adds up the lines.
    pub fn total(&self) -> Money {
        Money(self.lines.iter().map(|line| line.price.0).sum())
    }
}

/// One billed session.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct InvoiceLine {
    pub session: Session,
    pub price: Money,
}

/// Where an invoice is in its life. Voiding one frees its sessions to be billed again.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum InvoiceStatus {
    Created,
    Sent { on: NaiveDate },
    Void { on: NaiveDate },
}

/// The draft that goes with an invoice. The recipient is the invoice's buyer.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Email {
    pub subject: String,
    pub body: String,
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reads_sessions_from_file_names() {
        for (file_name, client, number) in
            [("2026-09-14_K.md", "K", 1), ("2026-09-14_K2.txt", "K2", 1), ("2026-09-14_K_2.md", "K", 2)]
        {
            let session = Session::from_file_name(file_name).unwrap();
            assert_eq!(session.date, NaiveDate::from_ymd_opt(2026, 9, 14).unwrap());
            assert_eq!((session.client.to_string().as_str(), session.number), (client, number));
        }
    }

    #[test]
    fn rejects_other_file_names() {
        for file_name in [
            "",
            "shopping.md",
            "2026-09-14.md",
            "2026-02-30_K.md",
            "2026-9-14_K.md",
            "2026-09-14_k.md",
            "2026-09-14_Kata.md",
            "2026-09-14_K_0.md",
            "2026-09-14_K_1.md",
            "2026-09-14_K_02.md",
            "2026-09-14_K_2_3.md",
            "2026-09-14_K copy.md",
        ] {
            assert!(Session::from_file_name(file_name).is_err(), "accepted {file_name:?}");
        }
    }

    #[test]
    fn sorts_sessions_by_date_first() {
        let [early, late] = ["2026-09-14_Z.md", "2026-10-01_A.md"].map(|name| Session::from_file_name(name).unwrap());
        assert!(early < late);
    }

    #[test]
    fn writes_money_with_two_decimals() {
        assert_eq!([Money(7250), Money(5), Money(0)].map(|money| money.to_string()), ["72.50", "0.05", "0.00"]);
    }
}
