//! Opens the database file and sets up its tables.

use std::path::Path;

use rusqlite::{Connection, Result};

/// The layout in `schema.sql`. SQLite stores this number inside the file.
const SCHEMA_VERSION: i64 = 1;

/// Opens the database at `path`, creating the file and its tables if it's new.
///
/// # Errors
///
/// Fails if the file can't be opened, isn't a database, or was made by a different version of the schema.
pub fn open(path: &Path) -> Result<Connection> {
    set_up(Connection::open(path)?)
}

fn set_up(mut connection: Connection) -> Result<Connection> {
    connection.pragma_update(None, "foreign_keys", true)?;
    let transaction = connection.transaction()?;
    match transaction.pragma_query_value(None, "user_version", |row| row.get(0))? {
        0 => {
            transaction.execute_batch(include_str!("schema.sql"))?;
            transaction.pragma_update(None, "user_version", SCHEMA_VERSION)?;
        }
        SCHEMA_VERSION => {}
        other => return Err(rusqlite::Error::IntegralValueOutOfRange(0, other)),
    }
    transaction.commit()?;
    Ok(connection)
}

#[cfg(test)]
mod tests {
    use super::*;

    const INVOICE: &str = "INSERT INTO invoice (number, client, seller, buyer, issued_on, due_on, email_subject, email_body)
        VALUES (?1, 'K', '{}', '{\"name\": \"Kovács Anna\"}', '2026-10-01', '2026-10-15', 'Invoice', 'Please find attached')";
    const LINE: &str =
        "INSERT INTO invoice_line (invoice, date, client, number, price) VALUES (?1, '2026-09-14', 'K', 1, 6000)";

    /// A database with client K and two invoices, the first of which bills a session.
    fn example() -> Connection {
        let connection = set_up(Connection::open_in_memory().unwrap()).unwrap();
        connection
            .execute("INSERT INTO client VALUES ('K', 'Kovács Anna', 'Budapest', 'k@example.com', NULL, 6000)", [])
            .unwrap();
        for number in ["2026-0001", "2026-0002"] {
            connection.execute(INVOICE, [number]).unwrap();
        }
        connection.execute(LINE, ["2026-0001"]).unwrap();
        connection
    }

    #[test]
    fn bills_a_session_only_once_until_voided() {
        let connection = example();
        assert!(connection.execute(LINE, ["2026-0002"]).is_err());
        connection
            .execute("UPDATE invoice SET status = 'void', status_on = '2026-10-02' WHERE number = '2026-0001'", [])
            .unwrap();
        connection.execute(LINE, ["2026-0002"]).unwrap();
    }

    #[test]
    fn keeps_void_invoices_void() {
        let connection = example();
        connection.execute("UPDATE invoice SET status = 'void', status_on = '2026-10-02'", []).unwrap();
        assert!(connection.execute("UPDATE invoice SET status = 'created', status_on = NULL", []).is_err());
    }

    #[test]
    fn finds_invoices_by_name_without_accents_and_by_email_text() {
        let connection = example();
        for query in ["kovacs", "attached", "\"2026-0001\""] {
            let first: String = connection
                .query_row(
                    "SELECT number FROM invoice_search WHERE invoice_search MATCH ?1 ORDER BY number",
                    [query],
                    |row| row.get(0),
                )
                .unwrap();
            assert_eq!(first, "2026-0001", "query {query}");
        }
    }

    #[test]
    fn finds_sessions_in_a_date_range() {
        let connection = example();
        for date in ["2026-08-31", "2026-09-01", "2026-09-30", "2026-10-01"] {
            connection.execute("INSERT INTO session VALUES (?1, 'K', 1)", [date]).unwrap();
        }
        let found: i64 = connection
            .query_row(
                "SELECT count(*) FROM session WHERE client = 'K' AND date BETWEEN '2026-09-01' AND '2026-09-30'",
                [],
                |row| row.get(0),
            )
            .unwrap();
        assert_eq!(found, 2);
    }

    #[test]
    fn reopens_its_own_file_and_rejects_other_versions() {
        let path = std::env::temp_dir().join(format!("bunnypsych-test-{}.db", std::process::id()));
        let _ = std::fs::remove_file(&path);
        open(&path).unwrap();
        let connection = open(&path).unwrap();
        connection.pragma_update(None, "user_version", SCHEMA_VERSION + 1).unwrap();
        drop(connection);
        let reopened = open(&path);
        std::fs::remove_file(&path).unwrap();
        assert!(reopened.is_err());
    }
}
