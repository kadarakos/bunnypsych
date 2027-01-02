-- Dates are text like 2026-09-14, so comparing them as text also compares them as dates.
-- Prices are whole cents.

-- One row with everything the user sets up once, as JSON.
CREATE TABLE settings (
    id      INTEGER PRIMARY KEY CHECK (id = 1),
    content TEXT NOT NULL CHECK (json_valid(content))
) STRICT;

CREATE TABLE client (
    key     TEXT PRIMARY KEY,
    name    TEXT NOT NULL,
    address TEXT NOT NULL,
    email   TEXT NOT NULL,
    tax_id  TEXT,
    rate    INTEGER NOT NULL CHECK (rate >= 0)
) STRICT;

-- A copy of what the notes folder holds, rebuilt on every scan.
-- The client may be missing from the client table: the app then asks for their details.
CREATE TABLE session (
    date   TEXT NOT NULL,
    client TEXT NOT NULL,
    number INTEGER NOT NULL CHECK (number > 0),
    PRIMARY KEY (date, client, number)
) STRICT, WITHOUT ROWID;

CREATE INDEX session_by_client ON session (client, date);

CREATE TABLE invoice (
    number        TEXT PRIMARY KEY,
    client        TEXT NOT NULL REFERENCES client (key),
    -- The practice and the client's details as they were on the issue date, as JSON.
    seller        TEXT NOT NULL CHECK (json_valid(seller)),
    buyer         TEXT NOT NULL CHECK (json_valid(buyer)),
    issued_on     TEXT NOT NULL,
    due_on        TEXT NOT NULL CHECK (due_on >= issued_on),
    status        TEXT NOT NULL DEFAULT 'created' CHECK (status IN ('created', 'sent', 'void')),
    status_on     TEXT,
    email_subject TEXT NOT NULL,
    email_body    TEXT NOT NULL,
    CHECK ((status = 'created') = (status_on IS NULL))
) STRICT;

CREATE INDEX invoice_by_date ON invoice (issued_on);

-- The session columns don't reference the session table, so an invoice survives its notes file being deleted.
CREATE TABLE invoice_line (
    invoice TEXT NOT NULL REFERENCES invoice (number),
    date    TEXT NOT NULL,
    client  TEXT NOT NULL,
    number  INTEGER NOT NULL,
    price   INTEGER NOT NULL CHECK (price >= 0),
    active  INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
    PRIMARY KEY (invoice, date, client, number)
) STRICT, WITHOUT ROWID;

-- No session can be on two invoices, unless the earlier one is void.
CREATE UNIQUE INDEX billed_once ON invoice_line (date, client, number) WHERE active = 1;

CREATE TRIGGER void_frees_sessions AFTER UPDATE OF status ON invoice WHEN new.status = 'void'
BEGIN
    UPDATE invoice_line SET active = 0 WHERE invoice = new.number;
END;

CREATE TRIGGER void_is_final BEFORE UPDATE OF status ON invoice WHEN old.status = 'void'
BEGIN
    SELECT raise(ABORT, 'a void invoice cannot be changed');
END;

-- Full-text search over invoices and their emails. It ignores accents: "kovacs" finds "Kovács".
CREATE VIRTUAL TABLE invoice_search USING fts5 (
    number, buyer, email_subject, email_body,
    tokenize = "unicode61 remove_diacritics 2"
);

CREATE TRIGGER index_invoice AFTER INSERT ON invoice
BEGIN
    INSERT INTO invoice_search
    VALUES (new.number, new.buyer ->> 'name', new.email_subject, new.email_body);
END;
