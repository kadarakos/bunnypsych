# BunnyPsych

A local, single-therapist invoicing workflow for a private psychology practice.

The idea: your calendar already knows who you saw. BunnyPsych reads those appointments, works out
which client each calendar nickname belongs to, turns the sessions into invoices, and eventually
places them as ready-to-send drafts in Proton Mail. Nothing is ever sent automatically — every
irreversible step needs a human click.

This is a proof of concept, not a certified invoicing system.

## Current state

The full round works against **mock** data:

**Ingest** a date range from the mock calendar → **resolve** unmatched and ambiguous nicknames →
**generate** one draft invoice per client → **approve** to assign the final number.

Google Calendar and Proton Mail are not connected yet; those are the next milestones.

## Quick start

Requires [uv](https://docs.astral.sh/uv/) and Python 3.15+ (uv handles the interpreter).

```powershell
uv sync
uv run streamlit run app.py
```

Open <http://127.0.0.1:8501>. On first launch the app asks you to create an encrypted vault and
choose a passphrase. **The passphrase is never stored — losing it means losing the data.**

Then, on the Overview page:

1. Pick a date range (defaults to the mock calendar's span).
2. Uncheck anything you do not want to bill, then click **Ingest selected**.
3. Open **Inbox** to create clients for unknown names and resolve the deliberate "Anna" collision.
4. Open **Invoices**, generate drafts, and approve one to watch the number get assigned.

## How it works

- **One encrypted vault.** Everything lives in a single AES-256-GCM encrypted JSON file
  (`data/vault.bpv`), rewritten atomically with an encrypted backup on every save. No database,
  no server, no cloud.
- **Idempotent ingest.** Appointments are keyed by a stable event id, so re-importing a range
  updates instead of duplicating. Manual decisions are sticky and survive re-sync.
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
src/bunnypsych/ui/      Streamlit pages
src/bunnypsych/mocks/   mock calendar adapter
data/mock_calendar.json the 19-event demo fixture
docs/                   plan, decision log, and developer handoff
tests/                  unit tests and Streamlit AppTest coverage
```

Read [docs/handoff.md](docs/handoff.md) for the developer-oriented tour, and
[docs/plan.md](docs/plan.md) for the full design.

## Privacy note

Therapy data is special-category personal data. The vault protects data at rest and in backups.
It does not protect against malware, keyloggers, or an unlocked machine. Running this locally with
real client data needs disk encryption (e.g. BitLocker), a retention policy, and a DPIA. Do not
publish a real vault or its backup.
