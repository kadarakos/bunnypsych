use std::collections::{BTreeMap, BTreeSet};

use chrono::NaiveDate;

use crate::{
    model::{Client, Email, Invoice, InvoiceLine, InvoiceStatus, Session, Settings},
    month::InvoiceMonth,
    numbering::find_duplicates,
};

/// Bills every session, with one invoice per client and invoice month.
///
/// # Arguments
///
/// * `sessions` - sessions that aren't on an active invoice yet
/// * `clients` - client details by the key used in file names
/// * `first_number` - the next free invoice number
///
/// # Errors
///
/// Creates no invoices at all if any session has an unknown client or shares its number with another.
pub fn create_invoices(
    sessions: &BTreeSet<Session>,
    clients: &BTreeMap<String, Client>,
    settings: &Settings,
    issued_on: NaiveDate,
    first_number: u32,
) -> Result<Vec<Invoice>, InvoicingError> {
    let due_on = settings.payment_terms.calculate_due_date(issued_on).ok_or(InvoicingError::DateOutOfRange)?;
    let duplicates = find_duplicates(sessions);
    if !duplicates.is_empty() {
        return Err(InvoicingError::DuplicateSessions(duplicates));
    }

    let mut groups: BTreeMap<(InvoiceMonth, &str), (&Client, Vec<InvoiceLine>)> = BTreeMap::new();
    let mut unknown = BTreeSet::new();
    for session in sessions {
        let month = InvoiceMonth::find(session.date).ok_or(InvoicingError::DateOutOfRange)?;
        match clients.get(&session.client) {
            Some(client) => {
                let line = InvoiceLine { session: session.clone(), price: client.session_price };
                groups.entry((month, &session.client)).or_insert((client, Vec::new())).1.push(line);
            }
            None => _ = unknown.insert(session.clone()),
        }
    }
    if !unknown.is_empty() {
        return Err(InvoicingError::UnknownClients(unknown));
    }

    let invoices =
        groups.into_iter().zip(u64::from(first_number)..).map(|(((month, key), (client, lines)), number)| {
            let mut invoice = Invoice {
                number,
                month,
                client: key.to_owned(),
                seller: settings.practice.clone(),
                buyer: client.party.clone(),
                issued_on,
                due_on,
                lines,
                status: InvoiceStatus::Created,
                email: Email::default(),
            };
            invoice.email = write_email(&invoice);
            invoice
        });
    Ok(invoices.collect())
}

fn write_email(invoice: &Invoice) -> Email {
    let Invoice { number, month, seller, buyer, due_on, .. } = invoice;
    let practice = &seller.party.name;
    Email {
        subject: format!("Invoice {number} – {practice}"),
        body: format!(
            "Dear {},\n\nPlease find attached invoice {number} for {}.\n\nAmount due: {} {}\nDue date: {due_on}\n\n\
             Kind regards,\n{practice}",
            buyer.name,
            month.format_long(),
            invoice.calculate_total(),
            seller.currency,
        ),
    }
}

#[derive(Debug, Clone, PartialEq, Eq, thiserror::Error)]
pub enum InvoicingError {
    #[error("some sessions belong to clients that aren't set up yet")]
    UnknownClients(BTreeSet<Session>),
    #[error("some files have the same client and session number")]
    DuplicateSessions(BTreeSet<Session>),
    #[error("a session date or the due date is past the supported calendar")]
    DateOutOfRange,
}

#[cfg(test)]
mod tests {
    use proptest::{collection::btree_map, prelude::*};

    use super::*;
    use crate::{
        model::{Party, PaymentTerms, Practice, Price, Total},
        pattern::DEFAULT_PATTERN,
    };

    fn build_party(name: &str) -> Party {
        Party { name: name.to_owned(), address: String::new(), email: String::new(), tax_id: None }
    }

    fn build_settings() -> Settings {
        Settings {
            practice: Practice {
                party: build_party("Bunny Practice"),
                iban: String::new(),
                currency: "EUR".to_owned(),
                service_description: "Psychotherapy session".to_owned(),
                tax_note: String::new(),
            },
            notes_folder: "notes".into(),
            file_name_pattern: DEFAULT_PATTERN.to_owned().try_into().unwrap(),
            invoices_folder: "invoices".into(),
            payment_terms: PaymentTerms::default(),
        }
    }

    fn build_date(day: u64) -> NaiveDate {
        NaiveDate::from_ymd_opt(2026, 1, 1).unwrap() + chrono::Days::new(day)
    }

    fn build_session(date: NaiveDate, client: &str, number: u32) -> Session {
        let file_name = format!("{client}-{number}-{}.md", date.format("%d-%m-%y"));
        Session { date, client: client.to_owned(), number: number.try_into().unwrap(), file_name }
    }

    /// Up to 40 sessions within a year, for any of the client keys.
    fn generate_sessions(keys: &'static str) -> impl Strategy<Value = BTreeSet<Session>> {
        let key = prop::sample::select(keys.chars().collect::<Vec<_>>());
        btree_map((key, 1..50_u32), 0..365_u64, 0..40).prop_map(|parts| {
            let build = |((key, number), day)| build_session(build_date(day), &String::from(key), number);
            parts.into_iter().map(build).collect()
        })
    }

    /// Clients A, B and C at any price.
    fn generate_clients() -> impl Strategy<Value = BTreeMap<String, Client>> {
        any::<[u32; 3]>().prop_map(|prices| {
            let build = |(key, price)| {
                (
                    String::from(key),
                    Client { party: build_party(&format!("Client {key}")), session_price: Price(price) },
                )
            };
            "ABC".chars().zip(prices).map(build).collect()
        })
    }

    proptest! {
        #![proptest_config(ProptestConfig::with_cases(2000))]

        #[test]
        fn bills_every_session_exactly_once(sessions in generate_sessions("ABC"), clients in generate_clients()) {
            let invoices = create_invoices(&sessions, &clients, &build_settings(), build_date(365), 1).unwrap();
            let billed: Vec<&Session> = invoices.iter().flat_map(|i| &i.lines).map(|line| &line.session).collect();
            prop_assert_eq!(billed.len(), sessions.len());
            prop_assert_eq!(billed.into_iter().cloned().collect::<BTreeSet<_>>(), sessions);
        }

        #[test]
        fn bills_the_right_client_at_their_price(
            sessions in generate_sessions("ABC"), clients in generate_clients(),
        ) {
            let invoices = create_invoices(&sessions, &clients, &build_settings(), build_date(365), 1).unwrap();
            for invoice in &invoices {
                let client = &clients[&invoice.client];
                prop_assert_eq!(&invoice.buyer, &client.party);
                prop_assert!(invoice.lines.iter().all(|line| line.session.client == invoice.client));
                let total = invoice.lines.len() as u64 * u64::from(client.session_price.0);
                prop_assert_eq!(invoice.calculate_total(), Total(total));
            }
        }

        #[test]
        fn makes_one_invoice_per_client_and_month_with_consecutive_numbers(
            sessions in generate_sessions("ABC"), clients in generate_clients(), first in any::<u32>(),
        ) {
            let invoices = create_invoices(&sessions, &clients, &build_settings(), build_date(0), first).unwrap();
            for invoice in &invoices {
                let days = invoice.month.find_days().unwrap();
                prop_assert!(invoice.lines.iter().all(|line| days.contains(&line.session.date)));
            }
            let groups: BTreeSet<_> = invoices.iter().map(|invoice| (invoice.month, &invoice.client)).collect();
            prop_assert_eq!(groups.len(), invoices.len());
            let numbers: Vec<u64> = invoices.iter().map(|invoice| invoice.number).collect();
            prop_assert_eq!(numbers, (u64::from(first)..).take(invoices.len()).collect::<Vec<_>>());
        }

        #[test]
        fn names_exactly_the_sessions_of_unknown_clients(
            sessions in generate_sessions("ABCXY"), clients in generate_clients(),
        ) {
            let unknown: BTreeSet<Session> =
                sessions.iter().filter(|session| "XY".contains(&session.client)).cloned().collect();
            let result = create_invoices(&sessions, &clients, &build_settings(), build_date(365), 1);
            if unknown.is_empty() {
                prop_assert!(result.is_ok());
            } else {
                prop_assert_eq!(result.unwrap_err(), InvoicingError::UnknownClients(unknown));
            }
        }
    }

    fn build_clients() -> BTreeMap<String, Client> {
        BTreeMap::from([("K".to_owned(), Client { party: build_party("Kovács Anna"), session_price: Price(6000) })])
    }

    #[test]
    fn names_the_folder_and_writes_the_email() {
        let sessions = BTreeSet::from([build_session(NaiveDate::from_ymd_opt(2026, 8, 31).unwrap(), "K", 5)]);
        let issued_on = NaiveDate::from_ymd_opt(2026, 9, 28).unwrap();
        let invoices = create_invoices(&sessions, &build_clients(), &build_settings(), issued_on, 42).unwrap();
        assert_eq!(invoices[0].format_folder_name(), "09-26-K-42");
        assert_eq!(invoices[0].email.subject, "Invoice 42 – Bunny Practice");
        assert_eq!(
            invoices[0].email.body,
            "Dear Kovács Anna,\n\nPlease find attached invoice 42 for September 2026.\n\nAmount due: 60.00 EUR\n\
             Due date: 2026-10-12\n\nKind regards,\nBunny Practice"
        );
    }

    #[test]
    fn refuses_sessions_with_the_same_number() {
        let sessions = [3, 4].map(|day| build_session(build_date(day), "K", 5)).into();
        let result = create_invoices(&sessions, &build_clients(), &build_settings(), build_date(31), 1);
        assert_eq!(result.unwrap_err(), InvoicingError::DuplicateSessions(sessions));
    }

    #[test]
    fn refuses_dates_past_the_calendar() {
        let late = BTreeSet::from([build_session(NaiveDate::MAX, "K", 5)]);
        for (sessions, issued_on) in [(BTreeSet::new(), NaiveDate::MAX), (late, build_date(0))] {
            let result = create_invoices(&sessions, &build_clients(), &build_settings(), issued_on, 1);
            assert_eq!(result.unwrap_err(), InvoicingError::DateOutOfRange);
        }
    }
}
