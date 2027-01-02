# BunnyPsych

Invoices for a small psychology practice, made entirely on your own computer.

Each session is a notes file whose name holds the date and the client's key:

| File name | Meaning |
|---|---|
| `2026-09-14_K.md` | session with client `K` on 14 September 2026 |
| `2026-09-14_K_2.md` | second session with `K` on the same day |
| `2026-09-14_K2.md` | session with another client whose initial is also K |

BunnyPsych reads the file names and never opens the notes.

## Status

The data models and the database schema are in place. Scanning the folder, creating invoices and the web page come next.

## Where to start reading

1. `src/model.rs`: the things the app works with, such as sessions, clients and invoices
2. `src/schema.sql`: how they are stored, and the rules the database enforces
3. `src/database.rs`: opening the database

## Development

Install [Rust](https://rustup.rs), then:

```bash
cargo test
cargo clippy --all-targets -- -D warnings
cargo fmt --check
```
