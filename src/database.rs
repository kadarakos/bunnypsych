use std::path::Path;

use rusqlite::Connection;

/// Version of `schema.sql`, stored in each database file.
const SCHEMA_VERSION: i64 = 1;

#[derive(Debug, thiserror::Error)]
pub enum OpenError {
    #[error("the database could not be opened: {0}")]
    Sqlite(#[from] rusqlite::Error),
    #[error("the database has version {0}, but this app needs version {SCHEMA_VERSION}")]
    WrongVersion(i64),
}

/// Opens the database at `path`, creating it if missing.
///
/// # Errors
///
/// Fails if the file is unreadable, not a database, or has another schema version.
pub fn open(path: &Path) -> Result<Connection, OpenError> {
    set_up(Connection::open(path)?)
}

#[cfg(test)]
pub fn open_in_memory() -> Connection {
    set_up(Connection::open_in_memory().unwrap()).unwrap()
}

fn set_up(mut connection: Connection) -> Result<Connection, OpenError> {
    connection.pragma_update(None, "foreign_keys", true)?;
    let transaction = connection.transaction()?;
    match transaction.pragma_query_value(None, "user_version", |row| row.get(0))? {
        0 => {
            transaction.execute_batch(include_str!("schema.sql"))?;
            transaction.pragma_update(None, "user_version", SCHEMA_VERSION)?;
        }
        SCHEMA_VERSION => {}
        other => return Err(OpenError::WrongVersion(other)),
    }
    transaction.commit()?;
    Ok(connection)
}

#[cfg(test)]
mod tests {
    use super::*;

    const INVOICE: &str = "INSERT INTO invoice
        (number, month, client, seller, buyer, service, issued_on, due_on, email_subject, email_body)
        VALUES (?1, '2026-09-01', 'K', '{}', '{\"name\": \"Kovács Anna\"}', 'Session', '2026-10-01', '2026-10-15',
            'Invoice ' || ?1, 'Please find attached')";
    /// Bills K's session 5 from a file with any name.
    const LINE: &str = "INSERT INTO invoice_line (invoice, client, session, date, file_name, price)
        VALUES (?1, 'K', 5, '2026-09-14', 'note ' || ?1, 6000)";
    const VOID: &str = "UPDATE invoice SET status = 'void', status_on = '2026-10-02' WHERE number = ?1";

    fn build_example() -> Connection {
        let connection = open_in_memory();
        for key in ["K", "L"] {
            connection
                .execute(
                    "INSERT INTO client VALUES (?1, 'Name', 'Budapest', 'k@example.com', 6000, 'Session', '{}')",
                    [key],
                )
                .unwrap();
        }
        for number in [1, 2] {
            connection.execute(INVOICE, [number]).unwrap();
        }
        connection.execute(LINE, [1]).unwrap();
        connection
    }

    #[test]
    fn bills_a_session_only_once_until_voided() {
        let connection = build_example();
        assert!(connection.execute(LINE, [2]).is_err());
        connection.execute(VOID, [1]).unwrap();
        connection.execute(LINE, [2]).unwrap();
    }

    #[test]
    fn keeps_another_clients_sessions_off_an_invoice() {
        let connection = build_example();
        assert!(connection.execute(&LINE.replace("'K'", "'L'"), [2]).is_err());
    }

    #[test]
    fn rejects_clients_with_blank_details() {
        let connection = build_example();
        for column in ["name", "address", "email", "service"] {
            assert!(connection.execute(&format!("UPDATE client SET {column} = ' '"), []).is_err(), "{column}");
        }
    }

    #[test]
    fn keeps_void_invoices_void() {
        let connection = build_example();
        connection.execute(VOID, [1]).unwrap();
        assert!(
            connection.execute("UPDATE invoice SET status = 'created', status_on = NULL WHERE number = 1", []).is_err()
        );
    }

    #[test]
    fn finds_invoices_by_name_without_accents_number_and_email_text() {
        let connection = build_example();
        for (query, expected) in [("kovacs", vec![1, 2]), ("attached", vec![1, 2]), ("2", vec![2])] {
            let mut statement = connection
                .prepare("SELECT rowid FROM invoice_search WHERE invoice_search MATCH ?1 ORDER BY rowid")
                .unwrap();
            let found: Vec<i64> = statement.query_map([query], |row| row.get(0)).unwrap().map(Result::unwrap).collect();
            assert_eq!(found, expected, "{query}");
        }
    }

    #[test]
    fn finds_sessions_in_a_date_range() {
        let connection = build_example();
        for date in ["2026-08-30", "2026-08-31", "2026-09-27", "2026-09-28"] {
            connection.execute("INSERT INTO session VALUES (?1, 'K', 1, ?1)", [date]).unwrap();
        }
        let query = "SELECT count(*) FROM session WHERE date BETWEEN '2026-08-31' AND '2026-09-27'";
        assert_eq!(connection.query_row(query, [], |row| row.get::<_, i64>(0)).unwrap(), 2);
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
        assert!(matches!(reopened, Err(OpenError::WrongVersion(2))));
    }
}
