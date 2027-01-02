# BunnyPsych

Invoices for a small psychology practice, made entirely on your own computer.

Each session is a notes file whose name says who it was with and when. `K-5-14-09-26.md` is the 5th session with client
`K`, on 14 September 2026. BunnyPsych reads the file names and never opens the notes.

## File names

You can describe your own naming with a pattern. Files that don't fit it are skipped.

| Pattern | Example |
|---|---|
| `{client}-{session}-{day}-{month}-{year}` (default) | `K-5-14-09-26.md` |
| `{year}{month}{day} {client} {session}*` | `20260914 K 5 about sleep.txt` |

- `{client}` is any run of letters and digits, such as an initial.
- `{session}` counts all sessions with that client.
- `*` stands for any text.

## Invoices

- **Month:** each week belongs to the month its Sunday falls in. September 2026 runs from Monday 31 August to
  Sunday 27 September.
- **Number:** one count for the whole practice, which never restarts.
- **Files:** each invoice gets a folder named after its month, client and number, such as `09-26-K-42`.

## Status

So far it has the invoicing logic (`src/invoicing.rs`) and the database layout (`src/schema.sql`), but no app to run.

## Development

Install [Rust](https://rustup.rs), then:

```bash
cargo test
cargo clippy --all-targets -- -D warnings
cargo fmt --check
```
