# BunnyPsych — POC Plan

A local, single-therapist invoicing workflow for a private psychology practice.

**Goal:** ingest confirmed appointments from Google Calendar, resolve the client behind each
nickname, generate invoices, and place them as ready-to-send drafts in Proton Mail.

**Status:** working POC. The mock end-to-end round is implemented and verified:
mock-calendar ingest → nickname resolution → draft invoices → approval. Google Calendar
and Proton Mail are still mock/manual. See [handoff.md](handoff.md) for the current state
and [decisions.md](decisions.md) for the decision log.

---

## 1. Principles

- One therapist, one Windows machine, one local app.
- Streamlit is the entire frontend; the "backend" is a plain Python package. No API server, no cloud DB.
- Human approval at every irreversible step. Nothing is sent automatically.
- Integrations sit behind adapters so the core workflow is testable without Google or Proton.
- Encrypted at rest: one AES-256-GCM encrypted JSON vault.
- Idempotent sync; manual decisions are sticky and never lost on re-sync.
- POC is not a certified invoicing system. Legal/accounting compliance is a separate decision.

---

## 2. Scope

### In scope

- Google Calendar ingestion of confirmed appointments (read-only)
- Client registry with nicknames, legal/invoice details, aliases
- Nickname collision detection and manual resolution
- Per-session billable review (no-shows, cancellations)
- Invoice drafts, review, approval, sequential numbering, PDF
- Proton Mail draft creation with PDF attached
- `.eml` fallback when Proton Bridge is unavailable
- Encrypted vault, backups, demo seed, automated tests

### Out of scope (POC)

- Multi-user / multi-therapist, roles, cloud sync
- Automatic sending, payment collection, reminders
- Credit notes or corrections beyond void-and-reissue
- NAV / e-invoicing / accounting-system integration
- Therapy notes, EHR features, client portal, mobile app
- Writing back to Google Calendar

### POC success test

Seed or sync 6–8 appointments. Resolve two clients sharing the nickname "Anna". Generate three
invoices, approve them, and confirm three Proton drafts contain the correct PDFs. Send one
manually and mark it sent. Restart the app and confirm every link, invoice, and status survived.

---

## 3. Architecture

```
Streamlit UI (localhost only)
├── overview         ingest mock calendar by date range
├── inbox            resolve unmatched / ambiguous nicknames
├── clients          client registry and rate overrides
├── invoices         draft generation and approval
└── settings         practice, billing, calendar, mail, vault
        │
        ▼
Domain services (pure Python, unit-tested)
├── matching.py      nickname → client, collisions, sticky links
├── ingestion.py     idempotent calendar upsert
├── invoicing.py     periods, totals, numbering, approval
├── pdf.py           invoice PDF from an immutable snapshot (planned)
└── vault.py         encrypted JSON, atomic writes, migrations
        │
        ├── mocks/calendar.py    local JSON fixture adapter (current)
        ├── Google Calendar adapter (read-only, planned)
        └── Mail adapter (planned)
            ├── Proton Bridge IMAP → append to Drafts
            └── .eml export fallback
```

### Vault

- Whole-file AES-256-GCM encryption.
- Key derived from passphrase with scrypt and a random salt.
- Atomic replace plus a `.bak` copy on every save.
- Schema version from day one so migrations are possible.
- Entire file rewritten on save; acceptable for hundreds or low thousands of records.
- If the data set ever outgrows this, migrate to SQLCipher.

### Concurrency

- Single writer. Streamlit can run multiple tabs in one process, so use one shared vault resource
  plus a lock, or explicitly enforce a single tab.
- Two app instances pointing at the same vault file are unsupported for the POC.

### Stack

- Latest stable CPython that the full dependency set supports, managed and pinned by `uv`
  (`.python-version`, `pyproject.toml`, `uv.lock`). Do not use the system Python.
- Streamlit, `cryptography`, `reportlab`, `google-api-python-client`, `google-auth`, `tzdata`.
- Dev: `pytest`, `ruff`, `pypdf` (PDF assertions).

---

## 4. Data model

### Client

| Field | Notes |
|---|---|
| `id` | stable internal id |
| `display_name` | nickname / internal name |
| `invoice_name` | legal name used on invoices |
| `email` | required before a mail draft can be created |
| `billing_address` | invoice address |
| `tax_id` | optional |
| `aliases` | additional nickname spellings |
| `full_rate` | optional per-client Full override |
| `sliding_scale_rate` | optional per-client Sliding scale override |
| `default_item_kind` | `full` or `sliding_scale` |
| `notes` | free text |
| `archived` | archived clients are excluded from auto-matching |
| timestamps | created / updated |

### Appointment

| Field | Notes |
|---|---|
| `id` | internal id |
| `calendar_id`, `event_id` | idempotency key |
| `recurring_event_id` | used for series-level collision memory |
| `nickname`, `raw_summary` | parsed and original calendar title |
| `start`, `end`, `local_date` | UTC plus local billing date |
| `google_status`, `etag` | source state |
| `status` | `unmatched` / `ambiguous` / `matched` / `ignored` |
| `client_id` | set when resolved |
| `link_source` | `auto` / `manual` / `ignored`; manual wins over re-sync |
| `billable` | `null` / `true` / `false` |
| `billing_note` | e.g. no-show, late cancellation |
| `invoice_id` | prevents double billing |

### Invoice

| Field | Notes |
|---|---|
| `id` | internal id |
| `number` | null until approval |
| `client_id` | owner |
| `buyer_snapshot` | frozen at approval |
| `seller_snapshot` | frozen at approval |
| `period_start`, `period_end` | billing period |
| `issue_date`, `due_date` | invoice dates |
| `currency`, `vat_rate` | snapshotted |
| `items[]` | Full or Sliding scale session lines |
| `subtotal`, `vat`, `total` | rounded line sums |
| `status` | `draft` → `approved` → `mail_draft_created` → `sent`, plus `void` |
| `notes` | invoice note |
| `mail_draft` | mode, recipient, subject, Message-ID, created timestamp |
| timestamps | created / approved / sent |

Line item: session reference, date, description, quantity, unit price, amount, `kind`
(`full` / `sliding_scale`).

### Activity log

Bounded, redacted list of approvals, links, syncs, and mail drafts inside the vault.

---

## 5. Matching and collisions

Normalize nicknames aggressively: Unicode NFKC, casefold, trim, collapse whitespace, strip
surrounding punctuation.

A client matches when the normalized nickname equals their normalized `display_name`,
`invoice_name`, or any alias.

### Resolution rules

| Matches | Result |
|---|---|
| 0 | `unmatched` — link existing client, create new client, or ignore |
| 1 | `matched` automatically |
| >1 | `ambiguous` — never guess; require a manual choice |

- **Manual link** → `link_source = manual`; sticky forever.
- **Ignore** → `link_source = ignored`; sticky forever.
- **Auto links are recomputed** when clients or aliases change, so new collisions surface instead
  of silently stealing events.
- **No silent alias creation.** Linking an event does not automatically add a colliding nickname as
  an alias. The alias editor warns about collisions.

### Reducing repeated collision work

- **Recurring-series memory:** on first manual resolution, map `recurring_event_id → client`.
  Future events in that series auto-link, with provenance shown as "series rule". This is the
  strongest available signal when the title contains only a nickname.
- **Collision report** listing every nickname shared by multiple active clients.
- **Duplicate suspicion:** same nickname within a short window, or events recreated by the platform,
  are flagged for review.

### Edge case

An event titled "Anna & Béla" is one appointment. For the POC it maps to one client record, which may
represent a couple. Splitting one event across two invoices is out of scope.

---

## 6. Google Calendar ingestion

### Access: service account (recommended)

- Create a GCP service account and download its JSON key.
- Share the therapist's calendar with the service-account email, read-only ("see all event details").
- Avoids the OAuth "Testing" trap where refresh tokens expire after about 7 days.
- No consent screen needed for a single-user practice.
- OAuth desktop flow can be supported as a fallback.

### Sync behavior

- Calendar API v3, `calendar.readonly`.
- Configurable window, default −90 / +30 days.
- `singleEvents=true`, ordered by start.
- Upsert keyed by `(calendar_id, event_id)` — idempotent.
- Skip cancelled, tentative (configurable), all-day, free/transparent, blank, and configurable
  ignore patterns (e.g. "Block", "Hold", "Private").
- On update: refresh times and etag; preserve client link, ignore flag, billable state.
- On deletion/cancellation: if not invoiced, mark hidden/removed; if already invoiced, keep and warn.
  Never silently alter a billed invoice.
- Store UTC timestamps plus the event's local date. Bill by local date in `Europe/Budapest`;
  handle DST with `zoneinfo`.
- Manual "Sync now" plus optional throttled sync on open. Timeouts and readable errors; no stack
  traces in the UI.

### Open input

Two or three anonymized event samples are needed to lock down parsing and confirm how cancellations
appear.

---

## 7. Invoice lifecycle

1. Pick a billing period (default: the range of unbilled sessions; previous calendar month when empty).
2. Review unbilled sessions grouped by client; toggle each session billable/non-billable with a reason.
3. Generate one draft invoice per client with sessions in the period.
4. Review the draft: line items, notes, issue/due dates, PDF preview.
5. **Approve** → assign a sequential number, freeze snapshots, generate the PDF, lock the invoice.
6. **Create mail draft** → attach the PDF, place a draft in Proton Mail.
7. Therapist sends from Proton Mail, then marks the invoice **sent** in the app.

### Implemented in the current slice

Steps 1–5 minus the PDF: Overview ingests the mock calendar, Inbox resolves nicknames,
Invoices generates one draft per client and approves it. Numbering is consumed only on
approval, and drafts can be regenerated without duplicating sessions because each
appointment stores its `invoice_id`.

### Numbering

- Format `YYYY-0001`, counter per year, configurable prefix.
- Assigned only on approval, so abandoned drafts do not consume numbers.
- Voided invoices keep their number and are never renumbered.

### Money

- Two rate types: Full and Sliding scale, with practice defaults and optional per-client overrides.
- Each invoice item records which rate type was billed.
- Quantity 1; hourly mode can be added later through the same item schema.
- Global currency and VAT rate.
- Round each line to 2 decimals, then sum.
- Totals and rates snapshotted at approval.

### PDF contents

Practice details, buyer details, invoice number, issue date, service period, line items with dates,
subtotal, VAT, total, VAT note, IBAN/BIC, footer.

**Not a NAV-certified invoice.** If Hungarian e-invoicing or accounting compliance is required,
integrate a provider API (Billingo, Szamlazz.hu, etc.) instead of hand-rolling legal documents.

---

## 8. Proton Mail integration

Proton has no public personal-mail API. The practical path is Proton Mail Bridge.

- Requires a paid Proton plan and Bridge running and logged in locally.
- Connect to `127.0.0.1:1143` via IMAP with STARTTLS (self-signed localhost certificate).
- Build a MIME message with the PDF attached and **append it to the Drafts folder** (discover via the
  `\Drafts` flag).
- Never send; SMTP is not used.
- Store Message-ID and draft metadata to avoid accidental duplicate drafts. "Recreate draft" is
  explicit and warned.
- Block draft creation when the client has no email.
- On connection or auth failure, show a readable error and offer the fallback.

### Fallback

Write a standards-compliant `.eml` with the PDF attached to `outbox/` and open the folder. This
allows the full POC to be demonstrated without Bridge. This writes one unencrypted file containing
client data; warn in the UI and offer deletion.

### Secrets

Bridge password and the Google service-account key should not live in the vault JSON. Prefer
Windows Credential Manager (`keyring`) or an environment variable for the POC. Final choice pending.

---

## 9. UI

| Page | Contents |
|---|---|
| **Unlock** | create or unlock the vault; show vault path and backup hint |
| **Overview** | counts and triage; mock-calendar ingest with a start/end range, one checkbox per event (all checked, ignored rows disabled), and the ingest action |
| **Inbox** | unresolved and ambiguous appointments only; create a missing client from a nickname, link existing, ignore, re-run auto matching |
| **Clients** | search, add, edit, archive; display name vs invoice name; email/address/tax ID; rate overrides; aliases; collision warnings; per-client counts |
| **Invoices** | period picker, unbilled preview, generate one draft per client, review, approve; approved invoices immutable |
| **Settings** | seller details, billing defaults, calendar config and auth status, mail config and connection test, templates, backup/passphrase change |

Additional planned Invoices actions: billable toggles per session, download PDF, create Proton draft,
mark sent, void, history. No editing of approved invoices. No sending from the app.

---

## 10. Security and privacy

- AES-256-GCM, scrypt-derived key, random salt, new nonce per save; detect wrong passphrase and
  tampering.
- Passphrase only in memory; explicit lock; optional idle lock; never logged.
- Bind Streamlit to `127.0.0.1`; disable telemetry; keep XSRF protection.
- No PII in application logs; redact errors.
- Encrypted `.bak` on every save; "download encrypted backup" action; documented, tested restore.
- Avoid persistent unencrypted PDFs; generate on demand. Exception: `.eml` fallback, with warning.
- Google service-account key and Proton password handled via file ACL / Credential Manager, never git.
  `.env` only for local development.
- GDPR reality check: therapy data is special-category data. The POC protects data at rest and in
  backups; it does not protect against malware, keyloggers, or an unlocked machine. Production use
  needs a DPIA, retention/deletion policy, BitLocker, and a proper access-control story.

---

## 11. Testing

### Unit tests

- **crypto:** roundtrip, wrong passphrase, tamper detection, passphrase change.
- **vault:** atomic save, backup, schema migration, idempotent upsert, manual link survives re-sync.
- **matching:** case/whitespace/Unicode, alias collisions appearing and disappearing, sticky
  manual/ignored, series rule, ambiguous candidates.
- **invoicing:** period boundaries, DST dates, per-client rate override, rounding, numbering only on
  approval, void releases sessions, no double billing.
- **PDF:** renders non-empty and contains number/client/total (text extraction).
- **mail:** recipients, subject/body substitution, attachment filename and MIME type; fake IMAP
  adapter exercising append success and failure.

### Fixtures

Anonymized Google event shapes: normal, recurring, all-day, cancelled, tentative, free, renamed,
duplicate. Demo seed creates a full end-to-end data set including an intentional "Anna" collision.

### Manual E2E

Checklist run against real Google and Proton before declaring the POC complete.

---

## 12. Build order

| Milestone | Deliverable | Acceptance |
|---|---|---|
| **M0** | Decisions recorded in `docs/decisions.md` | No ambiguity left on the must-decides |
| **M1** | uv project, pinned Python, vault/crypto, settings, app shell | Create/unlock/restart works; crypto tests pass |
| **M2** | Clients, appointments, mock ingest, matching, Inbox UI | Start/end ingest is idempotent; collision demo resolves and survives restart |
| **M3** | Google adapter, service-account setup doc, sync | Real calendar sync idempotent; updates/cancellations handled |
| **M4** | Invoicing (draft + approve), PDF, review | Correct totals; number on approval; approved invoice immutable |
| **M5** | Proton Bridge adapter, `.eml` fallback | Draft with PDF appears in Proton; failures actionable |
| **M6** | Dashboard, backups, docs, E2E pass | Full workflow demonstrated twice from a clean vault |

Done: M0–M2, plus the draft/approve half of M4. Remaining: real Google and Proton adapters,
billable toggles, PDF, and void.

Rough effort: 4–6 focused working days, assuming Google and Proton access is ready. The calendar and
mail integrations are the unpredictable parts.

---

## 13. Guiding decisions

These are listed in full in [decisions.md](decisions.md). Summary of assumed defaults:

- English UI, `Europe/Budapest`, one calendar, one therapist.
- EUR, Full and Sliding scale rates, 0% VAT with a configurable note.
- One invoice per client per month, generated on demand.
- Manual billable toggle per session; no custom line items in v1 (schema ready).
- Approved invoices immutable; void and reissue.
- Proton Bridge primary, `.eml` fallback; never auto-send.
- Service account for Google; passphrase prompt on launch (no saved password).
- No persistent unencrypted PDFs.
- Latest stable Python supported by the stack, managed by `uv`.
