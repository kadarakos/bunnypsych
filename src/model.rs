use std::{fmt, num::NonZeroU32, path::PathBuf};

use chrono::{Days, NaiveDate};
use serde::{Deserialize, Serialize};

use crate::{month::InvoiceMonth, pattern::FileNamePattern, text::Text};

/// A session, identified by its client and number.
#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord)]
pub struct Session {
    pub date: NaiveDate,
    /// What stands for the client in file names, such as their initial.
    pub client: String,
    /// Counts all sessions with the client, from 1.
    pub number: NonZeroU32,
    pub file_name: String,
}

/// What one session costs, in cents.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Price(pub u32);

/// A sum of prices, in cents. It is wider than `Price`, so adding up an invoice can't overflow.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Total(pub u64);

impl fmt::Display for Price {
    fn fmt(&self, formatter: &mut fmt::Formatter) -> fmt::Result {
        Total(self.0.into()).fmt(formatter)
    }
}

impl fmt::Display for Total {
    fn fmt(&self, formatter: &mut fmt::Formatter) -> fmt::Result {
        write!(formatter, "{}.{:02}", self.0 / 100, self.0 % 100)
    }
}

/// The seller or buyer on an invoice.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Party {
    pub name: Text,
    pub address: Text,
    pub email: Text,
}

/// A completed intake, with everything the client's invoices need.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Client {
    pub party: Party,
    pub session_price: Price,
    /// What the client pays for, such as "Psychotherapy session".
    pub service: Text,
    pub payment_terms: PaymentTerms,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Practice {
    pub party: Party,
    pub tax_id: Text,
    pub iban: Option<Text>,
    /// ISO 4217 code, such as EUR.
    pub currency: Text,
    /// Why the invoice has no VAT.
    pub tax_note: Text,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Settings {
    pub practice: Practice,
    pub notes_folder: PathBuf,
    pub file_name_pattern: FileNamePattern,
    pub invoices_folder: PathBuf,
}

/// When an invoice is due.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum PaymentTerms {
    DaysAfterIssue(u16),
    /// Counts from the end of the invoice's calendar month, whenever the invoice is issued.
    DaysAfterMonthEnd(u16),
}

impl PaymentTerms {
    /// Returns `None` if the date is past the supported calendar.
    pub fn calculate_due_date(self, month: InvoiceMonth, issued_on: NaiveDate) -> Option<NaiveDate> {
        let (start, days) = match self {
            Self::DaysAfterIssue(days) => (issued_on, days),
            Self::DaysAfterMonthEnd(days) => (month.find_end_of_calendar_month()?, days),
        };
        start.checked_add_days(Days::new(days.into()))
    }
}

impl Default for PaymentTerms {
    fn default() -> Self {
        Self::DaysAfterMonthEnd(7)
    }
}

/// Copies names and prices, so that later changes to a client leave issued invoices intact.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Invoice {
    /// Counts all invoices of the practice and never restarts.
    pub number: u64,
    pub month: InvoiceMonth,
    pub client: String,
    pub seller: Practice,
    pub buyer: Party,
    pub service: Text,
    pub issued_on: NaiveDate,
    pub due_on: NaiveDate,
    pub lines: Vec<InvoiceLine>,
    pub status: InvoiceStatus,
    pub email: Email,
}

impl Invoice {
    /// Names the folder for the invoice's files, such as `09-26-K-42`.
    pub fn format_folder_name(&self) -> String {
        format!("{}-{}-{}", self.month, self.client, self.number)
    }

    pub fn calculate_total(&self) -> Total {
        sum_prices(self.lines.iter().map(|line| line.price))
    }
}

fn sum_prices(prices: impl Iterator<Item = Price>) -> Total {
    Total(prices.map(|price| u64::from(price.0)).sum())
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct InvoiceLine {
    pub session: Session,
    pub price: Price,
}

/// Voiding an invoice frees its sessions to be billed again.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum InvoiceStatus {
    Created,
    Sent { on: NaiveDate },
    Void { on: NaiveDate },
}

/// Addressed to the invoice's buyer.
#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct Email {
    pub subject: String,
    pub body: String,
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn writes_amounts_with_two_decimals() {
        assert_eq!([Price(7250), Price(5), Price(0)].map(|price| price.to_string()), ["72.50", "0.05", "0.00"]);
    }

    #[test]
    fn calculates_due_dates() {
        let build_date = |month, day| NaiveDate::from_ymd_opt(2026, month, day).unwrap();
        let september = InvoiceMonth::find(build_date(9, 14)).unwrap();
        for issued_on in [build_date(9, 28), build_date(10, 1)] {
            assert_eq!(PaymentTerms::default().calculate_due_date(september, issued_on), Some(build_date(10, 7)));
        }
        let two_weeks = PaymentTerms::DaysAfterIssue(14).calculate_due_date(september, build_date(9, 28));
        assert_eq!(two_weeks, Some(build_date(10, 12)));
    }

    #[test]
    fn adds_up_the_highest_prices_exactly() {
        assert_eq!(sum_prices([Price(u32::MAX); 3].into_iter()), Total(12_884_901_885));
        assert_eq!(sum_prices([].into_iter()), Total(0));
    }
}
