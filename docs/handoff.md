# BunnyPsych — Handoff for Next Session

Read this first. It is the fast path back into the project: what exists, how it fits together,
what is verified, and what to do next. Deeper design lives in [plan.md](plan.md); rationale lives in
[decisions.md](decisions.md).

Last updated: 2026-10-23.

---

## 1. What this is

A local, single-therapist invoicing workflow for a private psychology practice.

The end goal: pull confirmed appointments from Google Calendar, work out which client each
calendar nickname belongs to, generate invoices, and drop them as ready-to-send drafts in
Proton Mail. Nothing is ever sent automatically.

Current state: the whole round is implemented and demo-verified against **mock** data —
ingest → resolve names → draft invoices → approve. Google Calendar and Proton Mail are not
wired up yet; only the mock calendar adapter and an approval-only invoice path exist.

---

## 2. Run it

```powershell
# Refresh PATH first in every new shell
$env:Path = [Environment]::GetEnvironmentVariable('Path','User') + ';' + [Environment]::GetEnvironmentVariable('Path','Machine')

uv sync
uv run streamlit run app.py          # http://127.0.0.1:8501
```

The vault location is `data/vault.bpv` unless `BUNNYPSYCH_VAULT` overrides it. The mock calendar
is `data/mock_calendar.json` unless `BUNNYPSYCH_MOCK_CALENDAR` overrides it. On first launch the
app asks you to create a vault; the passphrase is never stored, so losing it loses the data.

Check a code change before committing:

```powershell
uv run ruff format .
uv run ruff check .
uv run ty check
uv run pytest
```

All four must be clean. Current baseline: **81 tests pass**.

---

## 3. Project layout

```
app.py                      Streamlit entry point (calls bunnypsych.ui.app.main)
src/bunnypsych/
  models.py                 Pydantic domain schema — the single source of truth
  vault.py                  encrypted JSON persistence + client CRUD
  crypto.py                 AES-256-GCM seal/open, scrypt KDF
  config.py                 paths (vault, mock calendar) with env overrides
  names.py                  normalize_name: NFKC, casefold, collapse, strip edge punctuation
  nickname.py               parse_nickname: strip noise from calendar titles
  rules.py                  default ignore-title patterns and noise tokens
  matching.py               nickname → client; sticky manual links; re-match
  ingestion.py              idempotent calendar upsert
  invoicing.py              unbilled lookup, draft generation, numbering, approval
  mocks/calendar.py         loads the JSON fixture, produces Appointment objects
  ui/
    app.py                  shell, sidebar nav, page routing
    auth.py                 create / unlock vault
    overview.py             date-range ingest with per-event checkboxes
    inbox.py                resolve unmatched / ambiguous nicknames
    invoices.py             period picker, draft preview, approve
    clients.py              client CRUD, aliases, rate overrides
    settings.py             practice / billing / calendar / mail / vault tabs
    common.py               flash() and shared helpers
data/mock_calendar.json     the 19-event fixture (committed)
docs/                       plan.md, decisions.md, this file
scripts/demo_server.py      throwaway demo vault + app on port 8502 for verification
tests/                      unit + Streamlit AppTest coverage
```

---

## 4. The mental model

### Vault is the only store

Everything lives in one encrypted JSON document (`VaultData`): settings, clients, appointments,
invoices, per-year invoice counters, activity log. There is no database. `Vault` holds the
decrypted document in memory and you must call `vault.save()` after mutating it (the helper
methods like `add_client` save for you; service functions save at the end of a batch).

Whole-file AES-256-GCM with a scrypt-derived key. Every save writes an encrypted `.bak` first and
replaces the file atomically. Wrong passphrase and tampering are indistinguishable by design.

### Appointments carry their own link state

An `Appointment` is created from a calendar event and has:

- `nickname` — parsed from the title
- `status` — `unmatched | ambiguous | matched | ignored`
- `client_id` — set only when `matched`
- `link_source` — `auto | manual | ignored` (this is the stickiness flag)
- `invoice_id` — set when a draft invoice claims the session; this is what prevents double billing

Matching rules: 0 candidates → `unmatched`, exactly 1 → `matched` automatically, more than 1 →
`ambiguous` and never guessed. `manual` and `ignored` links are sticky forever and are never
overwritten by re-matching. Ignored calendar titles are stored with `status=ignored`, not dropped.

### Ingestion is an upsert, not an insert

`ingest_appointments` keys on the stable `event_id` derived from calendar id + title + start time.
Re-ingesting the same range updates times/titles but preserves manual links, ignores, and
invoiced rows. Already-invoiced events are never modified.

### Money and numbering

Exactly two line-item kinds: **Full** and **Sliding scale**, each with a practice-level rate and
an optional per-client override. Each client has a default item kind. Draft generation makes
**one invoice per client** for the period, using that client's default kind and resolved rate.

Invoice numbers are assigned **only at approval**, from a per-year counter, formatted with
`invoice_number_format` (default `{year}-{seq:04d}`) plus an optional prefix. Abandoned drafts
therefore never consume a number. Approved invoices are treated as immutable; the correction path
is void-and-reissue (not built yet).

---

## 5. What the UI does today

- **Overview** — metrics, then "Ingest mock calendar": start/end pickers defaulting to the
  fixture's span, one checkbox per event (all checked, ignored rows disabled and unchecked,
  invoiced rows locked), a status column, and "Ingest selected".
- **Inbox** — unmatched/ambiguous counts, "Re-run automatic matching", a "Create a missing
  client" form that links every event with that nickname, and per-appointment cards to link a
  candidate, apply the choice to all events with the nickname, or ignore.
- **Invoices** — period picker (defaults to the unbilled range), unbilled preview with type and
  rate, "Generate draft invoices", draft cards with line items and totals, and "Approve invoice".
- **Clients** — search, add, edit, archive/restore, aliases, per-client rate overrides and default
  item kind, plus collision warnings.
- **Settings** — practice details (IBAN/BIC, format-only validation), billing (both rates, default
  type, currency, VAT, number format/prefix, payment terms), calendar config, mail config, vault
  passphrase change and backup.

---

## 6. Verified behavior

`tests/` currently covers, and all pass:

- `test_crypto.py` / `test_vault.py` — roundtrip, wrong passphrase, tamper detection, passphrase
  change, atomic save, backup, client CRUD, plaintext never present in the vault file.
- `test_models.py` — schema rules, rate resolution, IBAN/BIC normalization (including a
  format-valid IBAN with fake check digits), invoice totals.
- `test_nickname.py` / `test_mock_calendar.py` — title parsing and fixture shape.
- `test_matching.py` — 0/1/many matches, archived exclusion, sticky manual and ignored links,
  re-matching surfacing new collisions without touching manual ones.
- `test_ingestion.py` — idempotent upsert, manual links preserved, invoiced rows frozen, and the
  fixture producing the expected matched/unmatched/ambiguous/ignored split.
- `test_invoicing.py` — one draft per client, item kind and rate resolution, period filtering,
  exclusion of unmatched/archived/non-billable/already-invoiced, no duplicate invoices on re-run,
  sequential numbers on approval, approval requiring line items.
- `test_ui.py` — AppTest coverage of the default page, ingest, Inbox quick-create, and a full
  draft→approve run through the UI.

I also drove the real app in a browser against a throwaway demo vault: ingested 17 events,
created the missing "Béla", resolved three ambiguous Anna events, generated six drafts
(940.00 EUR), approved one as `DEMO-2026-0001`, and confirmed it persisted. `scripts/demo_server.py`
reproduces that setup on port 8502 (it uses its own `data/demo_vault.bpv`, which is gitignored).

---

## 7. Gotchas that will bite you

- **Streamlit widget keys are stateful.** Date pickers and checkboxes keep their value across
  reruns. If you change a default computed from data, an existing key will ignore it.
- **`st.rerun()` after mutations.** UI actions mutate the vault, `flash()` a message, then rerun.
  Read the flash queue once per run via `show_flash()` in `app.py`.
- **Pydantic models are strict.** `extra="forbid"`, strings stripped, money rounded to 2 places,
  and `Appointment` enforces that `matched` has a client and non-matched has none.
- **`Appointment` mutation order matters** only in spirit — validators run at construction, so set
  fields so the final state is consistent.
- **Changing `Course`-style enums means checking the JSON.** `VaultData` is validated on unlock, so
  a schema change that breaks old values surfaces as `CorruptVault`. There is no migration
  machinery yet; add one before any breaking schema change.
- **Tests must never touch `data/vault.bpv`.** Always build a vault under `tmp_path`.
- **`noise_tokens`/`ignore_titles` come from settings**, not constants, so parsing behavior is
  user-configurable and tests should pass them explicitly.

---

## 8. Proposed next steps

Ordered by value per unit of risk.

### 1. Per-session billable toggle (small, closes a plan gap)

The plan promises a manual billable toggle with a reason. `Appointment.billable` and
`billing_note` already exist and `unbilled_appointments` already skips `billable is False`.
Add a checkbox plus reason field in the Invoices preview, persist it, and show excluded sessions
so nothing silently disappears.

### 2. PDF generation from the snapshot (medium, unblocks mail)

`Invoice` already stores seller/buyer snapshots, so a PDF renderer is deterministic. Use
ReportLab (or fpdf2) with a bundled font that covers Hungarian accents. Render from the snapshot
only — never from live client data — and regenerate on demand rather than storing unencrypted
files. Add a text-extraction test asserting number, client, and total appear.

### 3. Proton Mail draft via Bridge, plus `.eml` fallback (medium, the headline feature)

Build the mail adapter behind a small interface. Bridge path: IMAP `APPEND` to the folder carrying
the `\Drafts` flag, STARTTLS against the self-signed localhost cert, never SMTP. Fallback path:
write a standards-compliant `.eml` with the PDF attached into `outbox/`, with a clear warning that
it is unencrypted client data. Block drafting when the client has no email. Record
`MailDraftInfo` on the invoice and make recreating a draft explicit. The UI should move the
invoice to `mail_draft_created` and stop there.

### 4. Real Google Calendar adapter (medium, replaces the mock)

Implement the same `to_appointments` contract against the Google API using a service account.
The `event_id` must stay stable so ingestion remains an upsert. Handle cancellations: if not
invoiced, mark removed; if invoiced, keep and warn. Keep the mock adapter and its fixture so the
workflow stays demoable and testable without credentials.

### 5. Vault schema migration (small but load-bearing)

Add a `schema_version` migration step on unlock before the next breaking model change. Right now
`VaultData.schema_version` exists but nothing reads it, so a field rename today orphans real data.

### 6. Void and reissue (medium, needed for correctness)

Releasing sessions from a bad draft currently has no UI, and voided invoices must keep their
number. Add `void_invoice` that clears `invoice_id` on its appointments, marks the invoice
`void`, and supports reissue as a new numbered invoice.

### 7. Smaller polish

- Surface `ActivityEntry` history in the UI; the log is already written but invisible.
- Show per-client session counts in Clients.
- Add a "download encrypted backup" action and a documented restore procedure.
- Consider a `conftest.py` with shared vault/appointment fixtures; the test helpers are currently
  duplicated across `test_matching.py`, `test_ingestion.py`, and `test_invoicing.py`.

---

## 9. Open questions for the practice owner

These are still unresolved and affect design, not just polish:

1. **Compliance.** Is this internal bookkeeping, or must invoices satisfy NAV / e-invoicing rules?
   If the latter, integrate a provider (Billingo, Szamlazz.hu) instead of hand-rolling PDFs.
2. **Proton setup.** Paid plan with Bridge installed? Which From address should drafts use?
3. **Google access.** Service account shared to the calendar, or OAuth desktop? Which calendar IDs?
4. **Client invoice fields.** Is name + email enough, or is a legal name and billing address
   mandatory? Is a tax ID ever needed?
5. **Billing policy.** Flat fee or hourly, session length, and the late-cancellation / no-show
   policy that decides when a session is still billable.
