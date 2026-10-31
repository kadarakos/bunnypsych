# BunnyPsych — Handoff for Next Session

Read this first. It is the fast path back into the project: what exists, how it fits together,
what is verified, and what to do next. Deeper design lives in [plan.md](plan.md); rationale lives in
[decisions.md](decisions.md).

Last updated: 2026-10-25.

---

## 1. What this is

A local, single-therapist invoicing workflow for a private psychology practice.

The end goal: pull confirmed appointments from Google Calendar, work out which client each
calendar nickname belongs to, generate invoices, and drop them as ready-to-send drafts in
Proton Mail. Nothing is ever sent automatically.

Current state: the whole round is implemented and demo-verified against **mock** data —
ingest → resolve names → draft invoices → approve. Google Calendar is wired up read-only through a
user OAuth login, calendar layers, and strict title patterns. Proton Mail is not wired up yet; the
invoice path stops at approval plus an `.eml`/mail-settings shell.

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
Google OAuth is configured from **Settings → Calendar**; see [google-setup.md](google-setup.md).

Check a code change before committing:

```powershell
uv run ruff format .
uv run ruff check .
uv run ty check
uv run pytest
```

All four must be clean. Current baseline: **131 tests pass**.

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
  patterns.py               strict title templates: literal text + (nickname)
  calendar_sync.py          provider events → appointments via layer patterns
  google_oauth.py           vault-backed OAuth state and token exchange
  rules.py                  default ignore-title patterns and noise tokens
  matching.py               nickname → client; sticky manual links; re-match
  ingestion.py              idempotent calendar upsert
  invoicing.py              unbilled lookup, draft generation, numbering, approval
  providers/base.py         provider protocol and shared types
  providers/mock.py         local fixture plugin
  providers/google.py       read-only OAuth + Calendar REST plugin
  mocks/calendar.py         loads the JSON fixture, keeps the legacy to_appointments helper
  ui/
    app.py                  shell, sidebar nav, page routing, OAuth callback hook
    auth.py                 create / unlock vault
    overview.py             fetch layers, preview matched events, ingest
    inbox.py                resolve unmatched / ambiguous nicknames
    invoices.py             period picker, draft preview, approve
    clients.py              client CRUD, aliases, rate overrides
    settings.py             practice / billing / calendar / mail / vault tabs
    calendar_settings.py    Google login, layers CRUD, pattern tester, sync defaults
    oauth_callback.py       consumes ?code=...&state=... after the Google redirect
    common.py               flash() and shared helpers
data/mock_calendar.json     the 19-event fixture (committed)
docs/                       plan.md, decisions.md, google-setup.md, this file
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

### Calendar layers and strict patterns

A `CalendarLayer` is one provider sub-calendar plus an ordered list of patterns. A provider is a
small plugin (`mock` or `google`) that lists calendars and fetches raw events. The mock provider
reads `data/mock_calendar.json`; the Google provider uses a read-only OAuth token and the Calendar
REST API.

Patterns are not regex. A template is literal text plus the single placeholder `(nickname)`, for
example `Session with (nickname).`. Literal regex metacharacters are escaped, whitespace is
normalised, matching is case-insensitive, and the whole title must match. The first matching
pattern wins. Events matching no pattern are skipped; events matching but hitting the
ignore-title regex are stored as `ignored`. The UI has a live tester next to every layer.

OAuth client ID/secret, the OAuth state nonce, and the access/refresh tokens are stored in the
encrypted vault. State must live in the vault because redirecting to Google destroys the Streamlit
session; the callback runs after unlock and verifies the state before exchanging the code.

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

`ingest_appointments` keys on the stable provider `event_id`. Mock ids are hashes of calendar id +
title + start; Google ids are prefixed with `google:<calendar_id>:`, so the same title in two
sub-calendars cannot collide. Re-ingesting the same range updates times/titles but preserves manual
links, ignores, and invoiced rows. Already-invoiced events are never modified.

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

- **Overview** — metrics, then "Fetch events": start/end pickers, one row per event matched by an
  enabled layer's patterns (all checked, ignored rows disabled and unchecked, invoiced rows
  locked), a status column, and "Ingest selected". Non-matching events are counted but not stored.
- **Inbox** — unmatched/ambiguous counts, "Re-run automatic matching", a "Create a missing
  client" form that links every event with that nickname, and per-appointment cards to link a
  candidate, apply the choice to all events with the nickname, or ignore.
- **Invoices** — period picker (defaults to the unbilled range), unbilled preview with type and
  rate, "Generate draft invoices", draft cards with line items and totals, and "Approve invoice".
- **Clients** — search, add, edit, archive/restore, aliases, per-client rate overrides and default
  item kind, plus collision warnings.
- **Settings** — practice details (IBAN/BIC, format-only validation), billing (both rates, default
  type, currency, VAT, number format/prefix, payment terms), calendar (Google login, layers,
  pattern tester, sync defaults), mail config, vault passphrase change and backup.

---

## 6. Verified behavior

`tests/` currently covers, and all pass:

- `test_crypto.py` / `test_vault.py` — roundtrip, wrong passphrase, tamper detection, passphrase
  change, atomic save, backup, client CRUD, plaintext never present in the vault file.
- `test_models.py` — schema rules, rate resolution, IBAN/BIC normalization (including a
  format-valid IBAN with fake check digits), invoice totals.
- `test_names_and_nickname.py` / `test_mock_calendar.py` — name normalization, title parsing, and
  fixture shape.
- `test_patterns.py` — literal text, `(nickname)` capture, case/whitespace normalisation, regex
  metacharacters treated literally, and friendly errors for unknown/duplicate/missing fields.
- `test_providers.py` — mock calendar listing/fetching, provider registry, Google calendar/event
  parsing, pagination, token refresh, HTTP error bodies, and clear "not configured" errors.
- `test_calendar_sync.py` — pattern filtering, skipped events, noise removal, ignored titles,
  sorting, and the full fixture through the default catch-all pattern.
- `test_google_oauth.py` — consent URL, vault-backed state, wrong/expired state, token storage,
  disconnect, and missing-credentials errors.
- `test_matching.py` — 0/1/many matches, archived exclusion, sticky manual and ignored links,
  re-matching surfacing new collisions without touching manual ones.
- `test_ingestion.py` — idempotent upsert, manual links preserved, invoiced rows frozen, and the
  fixture producing the expected matched/unmatched/ambiguous/ignored split.
- `test_invoicing.py` — one draft per client, item kind and rate resolution, period filtering,
  exclusion of unmatched/archived/non-billable/already-invoiced, no duplicate invoices on re-run,
  sequential numbers on approval, approval requiring line items.
- `test_ui.py` — AppTest coverage of the default page, fetch + ingest, calendar settings controls,
  Inbox quick-create, and a full draft→approve run through the UI.

I also drove the real app in a browser against a throwaway demo vault: unlocked it, fetched 19
events through the mock layer, saw the two ignored rows, ingested 17 appointments, and confirmed
the Settings → Calendar page renders the Google connection panel, OAuth client form, layer editor,
pattern tester, and sync defaults without errors. An earlier full-workflow browser pass created the
missing "Béla", resolved three ambiguous Anna events, generated six drafts (940.00 EUR), and
approved one as `DEMO-2026-0001`. `scripts/demo_server.py` reproduces that setup on port 8502 (it
uses its own `data/demo_vault.bpv`, which is gitignored).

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
  machinery yet; add one before any breaking schema change. The calendar-layer refactor is one such
  break: old demo vaults must be recreated.
- **Tests must never touch `data/vault.bpv`.** Always build a vault under `tmp_path`.
- **`noise_tokens`/`ignore_titles` come from settings**, not constants, so parsing behavior is
  user-configurable and tests should pass them explicitly.
- **OAuth redirect URI must match exactly.** The value registered in Google Cloud and the URL the
  app is actually served from must agree, including scheme, host, port, and trailing slash. If the
  app moves from 8501 to 8502, update both.
- **Testing-mode Google apps expire refresh tokens after about seven days.** Reconnect, publish the
  app, or use the service-account approach if that becomes painful.
- **Patterns are not regex.** Do not add arbitrary regex support casually; it would undo the point
  of the strict template language and make user mistakes much harder to explain.
- **Calendar fetches are explicit.** Overview caches the last fetch in `st.session_state`; changing
  the date range, layer, or patterns invalidates the cache and shows "Fetch events" again.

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

### 4. Calendar reconciliation for cancellations/deletions (medium)

Fetching currently upserts matching events but never marks disappeared events as removed. Add a
per-layer reconciliation step: events in the fetched window that are gone or cancelled should be
hidden if uninvoiced, and kept with a warning if already invoiced. Also add a "free/transparent"
skip option and optional tentative handling if the practice needs it.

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
3. **Client invoice fields.** Is name + email enough, or is a legal name and billing address
   mandatory? Is a tax ID ever needed?
4. **Billing policy.** Flat fee or hourly, session length, and the late-cancellation / no-show
   policy that decides when a session is still billable.
5. **Google testing mode.** Is a seven-day refresh-token expiry acceptable, or should the OAuth app
   be published (which may trigger Google verification for sensitive scopes)?
