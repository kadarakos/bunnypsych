use std::collections::{BTreeMap, BTreeSet};

use chrono::NaiveDate;

use crate::{
    model::{Client, Email, Invoice, InvoiceLine, InvoiceStatus, Practice, Session},
    month::InvoiceMonth,
    numbering::find_duplicates,
};

/// Bills the sessions of every client who completed their intake, with one invoice per client and invoice month.
///
/// # Arguments
///
/// * `sessions` - sessions that aren't on an active invoice yet
/// * `clients` - completed intakes by the key used in file names
/// * `first_number` - the next free invoice number
/// * `late_due_on` - the due date for invoices whose own due date is before `issued_on`
///
/// # Errors
///
/// Creates no invoices at all if two sessions to bill share their number, a due date has passed and there is no later
/// one to use, or a date is past the supported calendar.
pub fn create_invoices(
    sessions: &BTreeSet<Session>,
    clients: &BTreeMap<String, Client>,
    practice: &Practice,
    issued_on: NaiveDate,
    first_number: u32,
    late_due_on: Option<NaiveDate>,
) -> Result<Billing, InvoicingError> {
    let (billable, without_intake): (BTreeSet<Session>, BTreeSet<Session>) =
        sessions.iter().cloned().partition(|session| clients.contains_key(&session.client));
    let duplicates = find_duplicates(&billable);
    if !duplicates.is_empty() {
        return Err(InvoicingError::DuplicateSessions(duplicates));
    }

    let mut groups: BTreeMap<(InvoiceMonth, String), Vec<Session>> = BTreeMap::new();
    for session in billable {
        let month = InvoiceMonth::find(session.date).ok_or(InvoicingError::DateOutOfRange)?;
        groups.entry((month, session.client.clone())).or_default().push(session);
    }

    let create_invoice = |(((month, key), sessions), number): (((InvoiceMonth, String), Vec<Session>), u64)| {
        let Client { party, session_price, service, payment_terms } = &clients[&key];
        let due_on = payment_terms.calculate_due_date(month, issued_on).ok_or(InvoicingError::DateOutOfRange)?;
        let mut invoice = Invoice {
            number,
            month,
            client: key,
            seller: practice.clone(),
            buyer: party.clone(),
            service: service.clone(),
            issued_on,
            due_on: [Some(due_on), late_due_on]
                .into_iter()
                .flatten()
                .find(|due_on| *due_on >= issued_on)
                .ok_or(InvoicingError::DueDatePassed(due_on))?,
            lines: sessions.into_iter().map(|session| InvoiceLine { session, price: *session_price }).collect(),
            status: InvoiceStatus::Created,
            email: Email::default(),
        };
        invoice.email = write_email(&invoice);
        Ok(invoice)
    };
    let invoices = groups.into_iter().zip(u64::from(first_number)..).map(create_invoice).collect::<Result<_, _>>()?;
    Ok(Billing { invoices, without_intake })
}

/// What came of billing a set of sessions. Each session is in exactly one of the two.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Billing {
    pub invoices: Vec<Invoice>,
    /// Sessions of clients who haven't completed their intake.
    pub without_intake: BTreeSet<Session>,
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
    #[error("some files have the same client and session number")]
    DuplicateSessions(BTreeSet<Session>),
    #[error("the due date {0} has already passed")]
    DueDatePassed(NaiveDate),
    #[error("a session date or the due date is past the supported calendar")]
    DateOutOfRange,
}

#[cfg(test)]
mod tests {
    use proptest::{collection::btree_map, prelude::*};

    use super::*;
    use crate::{
        model::{Party, PaymentTerms, Practice, Price, Total},
        text::Text,
    };

    fn build_text(text: &str) -> Text {
        text.to_owned().try_into().unwrap()
    }

    fn build_party(name: &str) -> Party {
        Party { name: build_text(name), address: build_text("Budapest"), email: build_text("someone@example.com") }
    }

    fn build_practice() -> Practice {
        Practice {
            party: build_party("Bunny Practice"),
            tax_id: build_text("123"),
            iban: None,
            currency: build_text("EUR"),
            tax_note: build_text("Tax exempt."),
        }
    }

    fn build_client(name: &str, price: u32, payment_terms: PaymentTerms) -> Client {
        Client {
            party: build_party(name),
            session_price: Price(price),
            service: build_text(&format!("Therapy for {name}")),
            payment_terms,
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

    /// Clients A, B and C with any price and payment terms.
    fn generate_clients() -> impl Strategy<Value = BTreeMap<String, Client>> {
        any::<[(u32, u16, bool); 3]>().prop_map(|details| {
            let build = |(key, (price, days, after_month_end))| {
                let terms =
                    if after_month_end { PaymentTerms::DaysAfterMonthEnd } else { PaymentTerms::DaysAfterIssue };
                (String::from(key), build_client(&format!("Client {key}"), price, terms(days)))
            };
            "ABC".chars().zip(details).map(build).collect()
        })
    }

    proptest! {
        #![proptest_config(ProptestConfig::with_cases(2000))]

        #[test]
        fn puts_every_session_in_exactly_one_place(
            sessions in generate_sessions("ABCXY"), clients in generate_clients(),
        ) {
            let day = build_date(365);
            let billing = create_invoices(&sessions, &clients, &build_practice(), day, 1, Some(day)).unwrap();
            let waiting = sessions.iter().filter(|session| "XY".contains(&session.client)).cloned().collect();
            prop_assert_eq!(&billing.without_intake, &waiting);
            let billed: Vec<&Session> = billing.invoices.iter().flat_map(|i| &i.lines).map(|l| &l.session).collect();
            prop_assert_eq!(billed.len() + waiting.len(), sessions.len());
            prop_assert_eq!(billed.into_iter().cloned().chain(waiting).collect::<BTreeSet<_>>(), sessions);
        }

        #[test]
        fn follows_each_clients_intake(sessions in generate_sessions("ABC"), clients in generate_clients()) {
            let (issued_on, late_due_on) = (build_date(365), build_date(370));
            let billing =
                create_invoices(&sessions, &clients, &build_practice(), issued_on, 1, Some(late_due_on)).unwrap();
            let invoices = billing.invoices;
            for invoice in &invoices {
                let client = &clients[&invoice.client];
                prop_assert_eq!((&invoice.buyer, &invoice.service), (&client.party, &client.service));
                let due_on = client.payment_terms.calculate_due_date(invoice.month, issued_on).unwrap();
                prop_assert_eq!(invoice.due_on, if due_on < issued_on { late_due_on } else { due_on });
                prop_assert!(invoice.lines.iter().all(|line| line.session.client == invoice.client));
                let total = invoice.lines.len() as u64 * u64::from(client.session_price.0);
                prop_assert_eq!(invoice.calculate_total(), Total(total));
            }
        }

        #[test]
        fn makes_one_invoice_per_client_and_month_with_consecutive_numbers(
            sessions in generate_sessions("ABCXY"), clients in generate_clients(), first in any::<u32>(),
        ) {
            let billing = create_invoices(&sessions, &clients, &build_practice(), build_date(0), first, None).unwrap();
            let invoices = billing.invoices;
            for invoice in &invoices {
                let days = invoice.month.find_days().unwrap();
                prop_assert!(invoice.lines.iter().all(|line| days.contains(&line.session.date)));
            }
            let groups: BTreeSet<_> = invoices.iter().map(|invoice| (invoice.month, &invoice.client)).collect();
            prop_assert_eq!(groups.len(), invoices.len());
            let numbers: Vec<u64> = invoices.iter().map(|invoice| invoice.number).collect();
            prop_assert_eq!(numbers, (u64::from(first)..).take(invoices.len()).collect::<Vec<_>>());
        }
    }

    fn build_clients() -> BTreeMap<String, Client> {
        BTreeMap::from([("K".to_owned(), build_client("Kovács Anna", 6000, PaymentTerms::default()))])
    }

    #[test]
    fn names_the_folder_and_writes_the_email() {
        let sessions = BTreeSet::from([build_session(NaiveDate::from_ymd_opt(2026, 8, 31).unwrap(), "K", 5)]);
        let issued_on = NaiveDate::from_ymd_opt(2026, 9, 28).unwrap();
        let invoices =
            create_invoices(&sessions, &build_clients(), &build_practice(), issued_on, 42, None).unwrap().invoices;
        assert_eq!(invoices[0].format_folder_name(), "09-26-K-42");
        assert_eq!(invoices[0].email.subject, "Invoice 42 – Bunny Practice");
        assert_eq!(
            invoices[0].email.body,
            "Dear Kovács Anna,\n\nPlease find attached invoice 42 for September 2026.\n\nAmount due: 60.00 EUR\n\
             Due date: 2026-10-07\n\nKind regards,\nBunny Practice"
        );
    }

    #[test]
    fn refuses_sessions_with_the_same_number() {
        let sessions = [3, 4].map(|day| build_session(build_date(day), "K", 5)).into();
        let result = create_invoices(&sessions, &build_clients(), &build_practice(), build_date(31), 1, None);
        assert_eq!(result.unwrap_err(), InvoicingError::DuplicateSessions(sessions));
    }

    #[test]
    fn refuses_a_due_date_in_the_past() {
        let build_date = |month, day| NaiveDate::from_ymd_opt(2026, month, day).unwrap();
        let sessions = BTreeSet::from([build_session(build_date(9, 14), "K", 5)]);
        let create = |issued_on, late_due_on| {
            create_invoices(&sessions, &build_clients(), &build_practice(), issued_on, 1, late_due_on)
                .map(|billing| billing.invoices[0].due_on)
        };
        let (due_on, late) = (build_date(10, 7), build_date(10, 8));
        assert_eq!(create(due_on, None), Ok(due_on));
        assert_eq!(create(late, None), Err(InvoicingError::DueDatePassed(due_on)));
        assert_eq!(create(late, Some(due_on)), Err(InvoicingError::DueDatePassed(due_on)));
        assert_eq!(create(late, Some(build_date(10, 20))), Ok(build_date(10, 20)));
    }

    #[test]
    fn ignores_repeated_numbers_of_clients_without_intake() {
        let sessions = [3, 4].map(|day| build_session(build_date(day), "X", 5)).into();
        let billing = create_invoices(&sessions, &build_clients(), &build_practice(), build_date(31), 1, None);
        assert_eq!(billing, Ok(Billing { invoices: vec![], without_intake: sessions }));
    }

    #[test]
    fn refuses_dates_past_the_calendar() {
        let clients = BTreeMap::from([("K".to_owned(), build_client("Anna", 6000, PaymentTerms::DaysAfterIssue(14)))]);
        for (session_date, issued_on) in [(NaiveDate::MAX, build_date(0)), (build_date(0), NaiveDate::MAX)] {
            let sessions = BTreeSet::from([build_session(session_date, "K", 5)]);
            let result = create_invoices(&sessions, &clients, &build_practice(), issued_on, 1, None);
            assert_eq!(result, Err(InvoicingError::DateOutOfRange));
        }
    }
}
