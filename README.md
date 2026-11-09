# BunnyPsych

A local, single-therapist invoicing workflow for a private psychology practice.

The idea: your calendar already knows who you saw. BunnyPsych reads those appointments, works out
which client each calendar nickname belongs to, turns the sessions into invoices, and eventually
places them as ready-to-send drafts in Proton Mail. Nothing is ever sent automatically — every
irreversible step needs a human click.

This is a proof of concept, not a certified invoicing system.

## Current state

The full round works against **mock** data, and Google Calendar can be connected read-only through
an OAuth login:

**Connect** a Google account → **add** calendar layers with strict title patterns → **fetch** and
**ingest** matching sessions → **resolve** unmatched and ambiguous nicknames → **generate** one
draft invoice per client → **approve** to assign the final number.

Proton Mail is still not connected; mail drafts remain the next milestone. Google access is
read-only and uses the `calendar.readonly` scope.

## Setup (new machine)

**Repo:** <https://codeberg.org/kadar_akos/bunnypsych>

Requires [uv](https://docs.astral.sh/uv/). Python 3.15+ is declared in `pyproject.toml` (uv can
install/manage it).

```powershell
git clone https://codeberg.org/kadar_akos/bunnypsych.git
cd bunnypsych
uv sync
uv run streamlit run app.py
```

Open <http://127.0.0.1:8501> (default). On first launch the app asks you to create an encrypted
vault and choose a passphrase. **The passphrase is never stored — losing it means losing the
data.** Local vault/config data lives under `data/` and `config/` and is gitignored.

### PDF invoices (Typst)

Approved invoices can be downloaded as PDF via [Typst](https://typst.app/). The bundled Typst
binary is **not** committed — install `typst` and make sure it’s on your `PATH`, or set
`TYPST_PATH` to the `typst` executable. If Typst isn’t available, the UI shows a clear error on
download.

### Google Calendar (optional)

Google Calendar access is read-only (OAuth). Put credentials in `config/google_oauth.json` or
configure via environment/Settings as described in [docs/google-setup.md](docs/google-setup.md),
then connect a Google account and add a layer under **Settings → Calendar**. Never commit
`config/` or real vault files.

## Quick start (workflow)

The default vault starts with a mock calendar layer so the demo works without credentials.

1. Open **Overview / Sync calendars**, pick a calendar and date range.
2. Click **Fetch events** to run the layer’s title patterns.
3. Uncheck anything you do not want to bill, then click **Ingest selected**.
4. Open **Inbox** to create/link clients and resolve ambiguous nicknames.
5. Open **Invoices**, pick a period, **Generate draft invoices**, fill any missing required
   details (seller/client/tax/VAT note) if prompted, then **Approve** and **Download PDF**.

## How it works

- **One encrypted vault.** Everything lives in a single AES-256-GCM encrypted JSON file
  (`data/vault.bpv`), rewritten atomically with an encrypted backup on every save. No database,
  no server, no cloud.
- **Calendar plugins.** A provider lists calendars and fetches events. The mock provider reads the
  local fixture; the Google provider uses a read-only OAuth token stored in the vault.
- **Layers and strict patterns.** Each layer is one sub-calendar plus one or more title templates.
  `Session with (nickname).` matches that title shape and captures the nickname. Everything except
  `(nickname)` is literal text, not arbitrary regex. Events that match no pattern are skipped.
- **Idempotent ingest.** Appointments are keyed by a stable provider event id, so re-importing a
  range updates instead of duplicating. Manual decisions are sticky and survive re-sync.
- **No guessing.** A nickname that matches no client is `unmatched`, one that matches exactly one
  is linked automatically, and one that matches several becomes `ambiguous` and waits for you.
- **Numbers on approval.** Draft invoices have no number. Approving one consumes the next number
  from a per-year counter, so abandoned drafts never burn a number.

## Development

```powershell
uv run ruff format .
uv run ruff check .
uv run ty check
uv run pytest
```

The repository is laid out as a plain Python package with a thin Streamlit frontend:

```text
app.py                  Streamlit entry point
src/bunnypsych/         domain models, vault, and services
src/bunnypsych/providers/ calendar plugins (mock + Google)
src/bunnypsych/ui/      Streamlit pages
src/bunnypsych/mocks/   mock calendar fixture adapter
data/mock_calendar.json the 19-event demo fixture
docs/                   plan, decision log, Google setup, and developer handoff
tests/                  unit tests and Streamlit AppTest coverage
```

Read [docs/handoff.md](docs/handoff.md) for the developer-oriented tour,
[docs/google-setup.md](docs/google-setup.md) for OAuth setup, and
[docs/plan.md](docs/plan.md) for the full design.

## Privacy note

Therapy data is special-category personal data. The vault protects data at rest and in backups.
It does not protect against malware, keyloggers, or an unlocked machine. Running this locally with
real client data needs disk encryption (e.g. BitLocker), a retention policy, and a DPIA. Do not
publish a real vault or its backup.
