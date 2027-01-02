-- Dates are ISO 8601 text, which sorts chronologically. Prices are in cents.

CREATE TABLE settings (
    id      INTEGER PRIMARY KEY CHECK (id = 1),
    content TEXT NOT NULL CHECK (json_valid(content))
) STRICT;

-- Only clients with a completed intake.
CREATE TABLE client (
    key           TEXT PRIMARY KEY,
    name          TEXT NOT NULL CHECK (trim(name) <> ''),
    address       TEXT NOT NULL CHECK (trim(address) <> ''),
    email         TEXT NOT NULL CHECK (trim(email) <> ''),
    session_price INTEGER NOT NULL CHECK (session_price BETWEEN 0 AND 4294967295),
    service       TEXT NOT NULL CHECK (trim(service) <> ''),
    payment_terms TEXT NOT NULL CHECK (json_valid(payment_terms))
) STRICT;

-- Rebuilt from the notes folder on every scan.
-- It allows clients without an intake and repeated numbers, so that the app can show them.
CREATE TABLE session (
    file_name TEXT PRIMARY KEY,
    client    TEXT NOT NULL,
    number    INTEGER NOT NULL CHECK (number > 0),
    date      TEXT NOT NULL
) STRICT;

CREATE INDEX session_by_date ON session (date);
CREATE INDEX session_by_client ON session (client, number);

CREATE TABLE invoice (
    number        INTEGER PRIMARY KEY CHECK (number > 0),
    -- The first of the month, such as 2026-09-01.
    month         TEXT NOT NULL CHECK (month LIKE '%-01'),
    client        TEXT NOT NULL REFERENCES client (key),
    -- JSON copies from the issue date.
    seller        TEXT NOT NULL CHECK (json_valid(seller)),
    buyer         TEXT NOT NULL CHECK (json_valid(buyer)),
    service       TEXT NOT NULL,
    issued_on     TEXT NOT NULL,
    due_on        TEXT NOT NULL CHECK (due_on >= issued_on),
    status        TEXT NOT NULL DEFAULT 'created' CHECK (status IN ('created', 'sent', 'void')),
    status_on     TEXT,
    email_subject TEXT NOT NULL,
    email_body    TEXT NOT NULL,
    CHECK ((status = 'created') = (status_on IS NULL)),
    UNIQUE (number, client)
) STRICT;

CREATE INDEX invoice_by_month ON invoice (month);

-- No foreign key to session: an invoice outlives its notes files.
CREATE TABLE invoice_line (
    invoice   INTEGER NOT NULL,
    client    TEXT NOT NULL,
    session   INTEGER NOT NULL CHECK (session > 0),
    date      TEXT NOT NULL,
    file_name TEXT NOT NULL,
    price     INTEGER NOT NULL CHECK (price BETWEEN 0 AND 4294967295),
    active    INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
    PRIMARY KEY (invoice, session),
    FOREIGN KEY (invoice, client) REFERENCES invoice (number, client)
) STRICT, WITHOUT ROWID;

CREATE UNIQUE INDEX billed_once ON invoice_line (client, session) WHERE active = 1;

CREATE TRIGGER void_frees_sessions AFTER UPDATE OF status ON invoice WHEN new.status = 'void'
BEGIN
    UPDATE invoice_line SET active = 0 WHERE invoice = new.number;
END;

CREATE TRIGGER void_is_final BEFORE UPDATE OF status ON invoice WHEN old.status = 'void'
BEGIN
    SELECT raise(ABORT, 'a void invoice cannot be changed');
END;

-- Each rowid is an invoice number. Ignores accents, so "kovacs" finds "Kovács".
CREATE VIRTUAL TABLE invoice_search USING fts5 (
    buyer, email_subject, email_body,
    tokenize = "unicode61 remove_diacritics 2"
);

CREATE TRIGGER index_invoice AFTER INSERT ON invoice
BEGIN
    INSERT INTO invoice_search (rowid, buyer, email_subject, email_body)
    VALUES (new.number, new.buyer ->> 'name', new.email_subject, new.email_body);
END;
