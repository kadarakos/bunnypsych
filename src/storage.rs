use std::{
    collections::{BTreeMap, BTreeSet},
    num::NonZeroU32,
    ops::RangeInclusive,
};

use chrono::NaiveDate;
use rusqlite::{
    Connection, OptionalExtension, Result, Row, ToSql, Transaction, named_params, params,
    types::{Assign, FromSql, FromSqlError, FromSqlResult, ValueRef},
};
use serde::{Serialize, de::DeserializeOwned};

use crate::{
    model::{Client, Email, Invoice, InvoiceLine, InvoiceStatus, Party, Price, Session, Settings},
    month::InvoiceMonth,
    text::Text,
};

pub fn save_settings(connection: &Connection, settings: &Settings) -> Result<()> {
    connection.execute("INSERT OR REPLACE INTO settings (id, content) VALUES (1, ?1)", [Json(settings)])?;
    Ok(())
}

/// Returns `None` before the first setup.
pub fn load_settings(connection: &Connection) -> Result<Option<Settings>> {
    connection.query_row("SELECT content FROM settings", [], |row| Ok(row.get::<_, Json<_>>(0)?.0)).optional()
}

/// Adds the client, or updates the one with the same key.
pub fn save_client(connection: &Connection, key: &str, client: &Client) -> Result<()> {
    let Client { party: Party { name, address, email }, session_price, service, payment_terms } = client;
    connection.execute(
        "INSERT INTO client (key, name, address, email, session_price, service, payment_terms)
         VALUES (:key, :name, :address, :email, :session_price, :service, :payment_terms)
         ON CONFLICT (key) DO UPDATE SET name = :name, address = :address, email = :email,
             session_price = :session_price, service = :service, payment_terms = :payment_terms",
        named_params! {
            ":key": key,
            ":name": name,
            ":address": address,
            ":email": email,
            ":session_price": session_price.0,
            ":service": service,
            ":payment_terms": Json(payment_terms),
        },
    )?;
    Ok(())
}

/// Returns the clients by their key.
pub fn load_clients(connection: &Connection) -> Result<BTreeMap<String, Client>> {
    let read_client = |row: &Row| {
        let party = Party { name: row.get("name")?, address: row.get("address")?, email: row.get("email")? };
        let client = Client {
            party,
            session_price: Price(row.get("session_price")?),
            service: row.get("service")?,
            payment_terms: row.get::<_, Json<_>>("payment_terms")?.0,
        };
        Ok((row.get("key")?, client))
    };
    connection.prepare("SELECT * FROM client")?.query_map([], read_client)?.collect()
}

/// Replaces all sessions with the ones from a new scan.
pub fn replace_sessions(connection: &mut Connection, sessions: &BTreeSet<Session>) -> Result<()> {
    let transaction = connection.transaction()?;
    transaction.execute("DELETE FROM session", [])?;
    for Session { date, client, number, file_name } in sessions {
        transaction.execute(
            "INSERT INTO session (date, client, number, file_name) VALUES (?1, ?2, ?3, ?4)",
            params![date, client, number.get(), file_name],
        )?;
    }
    transaction.commit()
}

/// Returns the sessions on these days that aren't on an active invoice.
pub fn load_unbilled_sessions(connection: &Connection, days: &RangeInclusive<NaiveDate>) -> Result<BTreeSet<Session>> {
    let query = "SELECT * FROM session WHERE date BETWEEN ?1 AND ?2 AND NOT EXISTS (
        SELECT 1 FROM invoice_line AS line
        WHERE line.client = session.client AND line.session = session.number AND line.active = 1
    )";
    let read_session = |row: &Row| {
        Ok(Session {
            date: row.get("date")?,
            client: row.get("client")?,
            number: read_session_number(row, "number")?,
            file_name: row.get("file_name")?,
        })
    };
    connection.prepare(query)?.query_map([days.start(), days.end()], read_session)?.collect()
}

pub fn find_next_invoice_number(connection: &Connection) -> Result<u32> {
    connection.query_row("SELECT coalesce(max(number), 0) + 1 FROM invoice", [], |row| row.get(0))
}

/// Saves all invoices, or none if any of them can't be saved.
///
/// # Errors
///
/// Fails if a session is already on an active invoice, or an invoice number is taken.
pub fn save_invoices(connection: &mut Connection, invoices: &[Invoice]) -> Result<()> {
    let transaction = connection.transaction()?;
    for invoice in invoices {
        insert_invoice(&transaction, invoice)?;
    }
    transaction.commit()
}

fn insert_invoice(transaction: &Transaction, invoice: &Invoice) -> Result<()> {
    let Invoice { number, month, client, seller, buyer, service, issued_on, due_on, lines, status, email } = invoice;
    let Email { subject, body } = email;
    let (status_name, status_on) = split_status(*status);
    transaction.execute(
        "INSERT INTO invoice (number, month, client, seller, buyer, service, issued_on, due_on, status, status_on,
             email_subject, email_body)
         VALUES (:number, :month, :client, :seller, :buyer, :service, :issued_on, :due_on, :status, :status_on,
             :email_subject, :email_body)",
        named_params! {
            ":number": number,
            ":month": month,
            ":client": client,
            ":seller": Json(seller),
            ":buyer": Json(buyer),
            ":service": service,
            ":issued_on": issued_on,
            ":due_on": due_on,
            ":status": status_name,
            ":status_on": status_on,
            ":email_subject": subject,
            ":email_body": body,
        },
    )?;
    let active = !matches!(status, InvoiceStatus::Void { .. });
    for InvoiceLine { session: Session { date, client, number: session, file_name }, price } in lines {
        transaction.execute(
            "INSERT INTO invoice_line (invoice, client, session, date, file_name, price, active)
             VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7)",
            params![number, client, session.get(), date, file_name, price.0, active],
        )?;
    }
    Ok(())
}

/// Returns all invoices by number.
pub fn load_invoices(connection: &Connection) -> Result<Vec<Invoice>> {
    let mut lines = connection.prepare("SELECT * FROM invoice_line WHERE invoice = ?1 ORDER BY date, session")?;
    let read_line = |row: &Row| {
        let session = Session {
            date: row.get("date")?,
            client: row.get("client")?,
            number: read_session_number(row, "session")?,
            file_name: row.get("file_name")?,
        };
        Ok(InvoiceLine { session, price: Price(row.get("price")?) })
    };
    let read_invoice = |row: &Row| {
        let number = row.get("number")?;
        Ok(Invoice {
            number,
            month: row.get("month")?,
            client: row.get("client")?,
            seller: row.get::<_, Json<_>>("seller")?.0,
            buyer: row.get::<_, Json<_>>("buyer")?.0,
            service: row.get("service")?,
            issued_on: row.get("issued_on")?,
            due_on: row.get("due_on")?,
            lines: lines.query_map([number], read_line)?.collect::<Result<_>>()?,
            status: read_status(row)?,
            email: Email { subject: row.get("email_subject")?, body: row.get("email_body")? },
        })
    };
    connection.prepare("SELECT * FROM invoice ORDER BY number")?.query_map([], read_invoice)?.collect()
}

/// Marks an invoice as sent or void.
///
/// # Errors
///
/// Fails if there is no such invoice, or it is already void.
pub fn update_invoice_status(connection: &Connection, number: u64, status: InvoiceStatus) -> Result<()> {
    let (status_name, status_on) = split_status(status);
    let query = "UPDATE invoice SET status = ?2, status_on = ?3 WHERE number = ?1";
    match connection.execute(query, params![number, status_name, status_on])? {
        0 => Err(rusqlite::Error::QueryReturnedNoRows),
        _ => Ok(()),
    }
}

fn split_status(status: InvoiceStatus) -> (&'static str, Option<NaiveDate>) {
    match status {
        InvoiceStatus::Created => ("created", None),
        InvoiceStatus::Sent { on } => ("sent", Some(on)),
        InvoiceStatus::Void { on } => ("void", Some(on)),
    }
}

fn read_status(row: &Row) -> Result<InvoiceStatus> {
    let status: String = row.get("status")?;
    match (status.as_str(), row.get("status_on")?) {
        ("created", None) => Ok(InvoiceStatus::Created),
        ("sent", Some(on)) => Ok(InvoiceStatus::Sent { on }),
        ("void", Some(on)) => Ok(InvoiceStatus::Void { on }),
        _ => Err(FromSqlError::InvalidType.into()),
    }
}

fn read_session_number(row: &Row, column: &str) -> Result<NonZeroU32> {
    let number: u32 = row.get(column)?;
    NonZeroU32::new(number).ok_or_else(|| FromSqlError::OutOfRange(number.into()).into())
}

/// A value kept in one column as JSON.
struct Json<T>(T);

impl<T: Serialize> ToSql for Json<T> {
    fn to_sql(&self, assign: Assign) -> Result<()> {
        let json =
            serde_json::to_string(&self.0).map_err(|error| rusqlite::Error::ToSqlConversionFailure(error.into()))?;
        json.to_sql(assign)
    }
}

impl<T: DeserializeOwned> FromSql for Json<T> {
    fn column_result(value: ValueRef) -> FromSqlResult<Self> {
        serde_json::from_str(value.as_str()?).map(Self).map_err(FromSqlError::other)
    }
}

impl ToSql for Text {
    fn to_sql(&self, assign: Assign) -> Result<()> {
        self.to_string().to_sql(assign)
    }
}

impl FromSql for Text {
    fn column_result(value: ValueRef) -> FromSqlResult<Self> {
        String::column_result(value)?.try_into().map_err(FromSqlError::other)
    }
}

impl ToSql for InvoiceMonth {
    fn to_sql(&self, assign: Assign) -> Result<()> {
        self.get_first_of_calendar_month().to_sql(assign)
    }
}

impl FromSql for InvoiceMonth {
    fn column_result(value: ValueRef) -> FromSqlResult<Self> {
        Self::find(NaiveDate::column_result(value)?).ok_or(FromSqlError::InvalidType)
    }
}

#[cfg(test)]
mod tests {
    use proptest::{collection::btree_map, option, prelude::*};

    use super::*;
    use crate::{
        database::open_in_memory,
        model::{PaymentTerms, Practice},
        pattern::DEFAULT_PATTERN,
    };

    fn generate_text() -> impl Strategy<Value = Text> {
        any::<String>().prop_filter_map("blank", |text| text.try_into().ok())
    }

    fn generate_date() -> impl Strategy<Value = NaiveDate> {
        (0..36_525_u64).prop_map(|days| NaiveDate::from_ymd_opt(2000, 1, 1).unwrap() + chrono::Days::new(days))
    }

    fn generate_party() -> impl Strategy<Value = Party> {
        [generate_text(), generate_text(), generate_text()].prop_map(|[name, address, email]| Party {
            name,
            address,
            email,
        })
    }

    fn generate_practice() -> impl Strategy<Value = Practice> {
        (generate_party(), generate_text(), option::of(generate_text()), generate_text(), generate_text())
            .prop_map(|(party, tax_id, iban, currency, tax_note)| Practice { party, tax_id, iban, currency, tax_note })
    }

    fn generate_client() -> impl Strategy<Value = Client> {
        (generate_party(), any::<u32>(), generate_text(), any::<(bool, u16)>()).prop_map(
            |(party, price, service, (after_issue, days))| Client {
                party,
                session_price: Price(price),
                service,
                payment_terms: if after_issue {
                    PaymentTerms::DaysAfterIssue(days)
                } else {
                    PaymentTerms::DaysAfterMonthEnd(days)
                },
            },
        )
    }

    fn generate_status() -> impl Strategy<Value = InvoiceStatus> {
        prop_oneof![
            Just(InvoiceStatus::Created),
            generate_date().prop_map(|on| InvoiceStatus::Sent { on }),
            generate_date().prop_map(|on| InvoiceStatus::Void { on }),
        ]
    }

    /// An invoice for client K with any details.
    fn generate_invoice() -> impl Strategy<Value = Invoice> {
        let lines = btree_map(any::<NonZeroU32>(), (generate_date(), any::<String>(), any::<u32>()), 0..6);
        let dates = (generate_date(), generate_date(), 0..1000_u64);
        let email = any::<(String, String)>();
        let parties = (generate_practice(), generate_party(), generate_text());
        (1..=u64::from(u32::MAX), dates, parties, lines, generate_status(), email).prop_map(
            |(number, (day, issued_on, days), (seller, buyer, service), lines, status, (subject, body))| {
                let build_line = |(number, (date, file_name, price))| InvoiceLine {
                    session: Session { date, client: "K".to_owned(), number, file_name },
                    price: Price(price),
                };
                let mut lines: Vec<InvoiceLine> = lines.into_iter().map(build_line).collect();
                lines.sort_by(|left, right| left.session.cmp(&right.session));
                Invoice {
                    number,
                    month: InvoiceMonth::find(day).unwrap(),
                    client: "K".to_owned(),
                    seller,
                    buyer,
                    service,
                    issued_on,
                    due_on: issued_on + chrono::Days::new(days),
                    lines,
                    status,
                    email: Email { subject, body },
                }
            },
        )
    }

    proptest! {
        #[test]
        fn loads_the_same_clients_as_saved(
            clients in btree_map(any::<String>(), generate_client(), 0..5), update in generate_client(),
        ) {
            let connection = open_in_memory();
            for (key, client) in &clients {
                save_client(&connection, key, &update).unwrap();
                save_client(&connection, key, client).unwrap();
            }
            prop_assert_eq!(load_clients(&connection).unwrap(), clients);
        }

        #[test]
        fn loads_the_same_invoice_as_saved(client in generate_client(), invoice in generate_invoice()) {
            let mut connection = open_in_memory();
            save_client(&connection, "K", &client).unwrap();
            save_invoices(&mut connection, std::slice::from_ref(&invoice)).unwrap();
            prop_assert_eq!(load_invoices(&connection).unwrap(), vec![invoice]);
        }

        #[test]
        fn loads_the_same_practice_as_saved(practice in generate_practice()) {
            let connection = open_in_memory();
            let settings = Settings {
                practice,
                notes_folder: "notes".into(),
                file_name_pattern: DEFAULT_PATTERN.to_owned().try_into().unwrap(),
                invoices_folder: "invoices".into(),
            };
            save_settings(&connection, &settings).unwrap();
            let loaded = load_settings(&connection).unwrap().unwrap();
            prop_assert_eq!(serde_json::to_value(loaded).unwrap(), serde_json::to_value(settings).unwrap());
        }
    }

    fn build_session(day: u32, number: u32) -> Session {
        Session {
            date: NaiveDate::from_ymd_opt(2026, 9, day).unwrap(),
            client: "K".to_owned(),
            number: number.try_into().unwrap(),
            file_name: format!("{number}.md"),
        }
    }

    /// A database with client K and their sessions 1 to 4, on the 7th, 14th, 21st and 28th of September.
    fn build_example() -> (Connection, [Session; 4]) {
        let mut connection = open_in_memory();
        let text = |text: &str| Text::try_from(text.to_owned()).unwrap();
        let client = Client {
            party: Party { name: text("Anna"), address: text("Budapest"), email: text("anna@example.com") },
            session_price: Price(6000),
            service: text("Therapy"),
            payment_terms: PaymentTerms::default(),
        };
        save_client(&connection, "K", &client).unwrap();
        let sessions = [1, 2, 3, 4].map(|number| build_session(number * 7, number));
        replace_sessions(&mut connection, &sessions.clone().into()).unwrap();
        (connection, sessions)
    }

    fn build_invoice(connection: &Connection, number: u64, sessions: &[Session]) -> Invoice {
        let client = load_clients(connection).unwrap().remove("K").unwrap();
        let text = |text: &str| Text::try_from(text.to_owned()).unwrap();
        let day = NaiveDate::from_ymd_opt(2026, 9, 28).unwrap();
        Invoice {
            number,
            month: InvoiceMonth::find(sessions[0].date).unwrap(),
            client: "K".to_owned(),
            seller: Practice {
                party: client.party.clone(),
                tax_id: text("1"),
                iban: None,
                currency: text("EUR"),
                tax_note: text("Exempt"),
            },
            buyer: client.party,
            service: client.service,
            issued_on: day,
            due_on: day,
            lines: sessions.iter().cloned().map(|session| InvoiceLine { session, price: Price(6000) }).collect(),
            status: InvoiceStatus::Created,
            email: Email::default(),
        }
    }

    #[test]
    fn finds_unbilled_sessions_within_the_days() {
        let (mut connection, [first, second, third, _]) = build_example();
        let days = first.date..=third.date;
        let invoice = build_invoice(&connection, 1, std::slice::from_ref(&second));
        save_invoices(&mut connection, &[invoice]).unwrap();
        assert_eq!(load_unbilled_sessions(&connection, &days).unwrap(), [first.clone(), third.clone()].into());

        let status = InvoiceStatus::Void { on: third.date };
        update_invoice_status(&connection, 1, status).unwrap();
        assert_eq!(load_invoices(&connection).unwrap()[0].status, status);
        assert_eq!(load_unbilled_sessions(&connection, &days).unwrap(), [first, second, third].into());
    }

    #[test]
    fn keeps_a_session_billed_after_its_file_is_renamed() {
        let (mut connection, [first, ..]) = build_example();
        let invoice = build_invoice(&connection, 1, std::slice::from_ref(&first));
        save_invoices(&mut connection, &[invoice]).unwrap();
        let renamed = Session { file_name: "renamed.md".to_owned(), ..first.clone() };
        replace_sessions(&mut connection, &[renamed].into()).unwrap();
        assert_eq!(load_unbilled_sessions(&connection, &(first.date..=first.date)).unwrap(), BTreeSet::new());
    }

    #[test]
    fn saves_all_invoices_or_none() {
        let (mut connection, [first, second, third, fourth]) = build_example();
        assert_eq!(find_next_invoice_number(&connection).unwrap(), 1);
        let saved =
            [(1, [first.clone()]), (2, [second])].map(|(number, lines)| build_invoice(&connection, number, &lines));
        save_invoices(&mut connection, &saved).unwrap();

        let repeats_first = [(3, vec![third]), (4, vec![fourth, first])]
            .map(|(number, lines)| build_invoice(&connection, number, &lines));
        assert!(save_invoices(&mut connection, &repeats_first).is_err());

        assert_eq!(load_invoices(&connection).unwrap(), saved);
        assert_eq!(find_next_invoice_number(&connection).unwrap(), 3);
    }

    #[test]
    fn refuses_to_update_missing_invoices() {
        let (connection, [first, ..]) = build_example();
        assert!(update_invoice_status(&connection, 9, InvoiceStatus::Sent { on: first.date }).is_err());
    }

    #[test]
    fn starts_without_settings() {
        assert!(load_settings(&open_in_memory()).unwrap().is_none());
    }
}
