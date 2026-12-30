# BunnyPsych

A local, single-therapist invoicing workflow for a private psychology practice.
The calendar already knows who you saw, BunnyPsych reads the appointments, works out
which client each calendar nickname belongs to, turns the sessions into invoices, and
places them as ready-to-send drafts. Nothing is ever sent automatically — every
irreversible step needs a human click.

## Browser version

[`web/`](web/README.md) holds a version that runs entirely in the browser: no server sees the
passphrase or client data, and there is nothing to install. The rest of this page describes the
Streamlit app.

## Current state

The full round works against **mock** data, and Google Calendar can be connected read-only through
an OAuth login:

**Connect** a Google account → **add** calendar layers with strict title patterns → **fetch** and
**ingest** matching sessions → **resolve** unmatched and ambiguous nicknames → **generate** one
draft invoice per client → **approve** to assign the final number.

Proton Mail is still not connected; mail drafts remain the next milestone. Google access is
read-only and uses the `calendar.readonly` scope.

## Setup (new machine)

Everything is installed and launched with one script. The only prerequisites are a POSIX shell
(Linux/macOS; on Windows use Git Bash/WSL or the PowerShell instructions below) and either
`curl` or `wget`:

```bash
git clone https://codeberg.org/kadar_akos/bunnypsych.git
cd bunnypsych
chmod +x setup.sh run.sh
./setup.sh
```

`setup.sh` will:

1. install [uv](https://docs.astral.sh/uv/) if it is missing (official standalone installer),
2. install the required Python (from `.python-version`) via uv,
3. sync all dependencies from the lockfile (`uv sync`),
4. install Typst for invoice PDFs by downloading the official release binary into
   `~/.local/bin` (no Rust/cargo needed; see below),
5. launch the app in your browser.

Use `./setup.sh --check` to verify the environment without installing anything, and `./run.sh`
as the lightweight launcher once everything is installed. On Linux, double-clicking `setup.sh` /
`run.sh` works in most file managers (choose “Run” / “Run in Terminal”, and allow executing the
file once). Streamlit binds to <http://127.0.0.1:8501> by default.

On first launch the app asks you to create an encrypted vault and choose a passphrase. **The
passphrase is never stored — losing it means losing the data.** Local vault/config data lives
under `data/` and `config/` and is gitignored.

<details>
<summary>Windows (PowerShell) quick start</summary>

```powershell
git clone https://codeberg.org/kadar_akos/bunnypsych.git
cd bunnypsych
uv sync
uv run streamlit run app.py
```

Install [uv](https://docs.astral.sh/uv/) first if you do not have it.
</details>

### Google Calendar (optional, read-only)

The mock calendar works without any credentials. To connect your real Google Calendar you need
**Google OAuth client credentials**. This is the only secret the app needs.

1. In [Google Cloud Console](https://console.cloud.google.com/), create a project and **enable
   the Google Calendar API** (APIs & Services → Library).
2. Create an **OAuth client ID** of type **Web application**
   (APIs & Services → Credentials → Create credentials). Add your Google account as a **test
   user** on the OAuth consent screen while the app is in *Testing* mode.
3. Register the **redirect URI** the app uses, by default
   `http://127.0.0.1:8501/` (same host/port where Streamlit runs). The app shows the exact URI
   to register under **Settings → Calendar → OAuth client settings**.
4. Provide the credentials in **one** of these ways (all gitignored/encrypted — never commit
   them):
   - **Config file (recommended):** create `config/google_oauth.json` in the repo root’s
     `config/` folder:

     ```json
     {
       "google_client_id": "1234567890-abc.apps.googleusercontent.com",
       "google_client_secret": "GOCSPX-xxxxxxxxxxxxxxxx",
       "google_redirect_uri": "http://127.0.0.1:8501/"
     }
     ```

     (`client_id` / `client_secret` / `redirect_uri` are accepted as aliases.)
   - **Environment / `.env`:** copy `.env.example` to `.env` in the project root and set
     `BUNNYPSYCH_GOOGLE_CLIENT_ID`, `BUNNYPSYCH_GOOGLE_CLIENT_SECRET`,
     `BUNNYPSYCH_GOOGLE_REDIRECT_URI` (or the `GOOGLE_*` equivalents).
   - **In the app:** **Settings → Calendar → OAuth client settings**, then save (stored inside
     the encrypted vault).
5. In the app: **Settings → Calendar → Connect Google account**, complete Google’s consent
   screen (Calendar read-only scope). Access/refresh tokens are stored inside the encrypted
   vault. If you see a *403 insufficient authentication scopes* error, Disconnect and Connect
   again so the Calendar scope is granted afresh.

See [docs/google-setup.md](docs/google-setup.md) for the full walkthrough, including
testing-mode refresh-token expiry (tokens can expire after ~7 days while your Google app is in
Testing mode — just connect again).

### Migrating existing data (optional)

Clients, appointments, invoices, settings, and connected Google tokens all live inside the
encrypted vault `data/vault.bpv`. To move them to another machine, copy `data/vault.bpv`
(and optionally `data/vault.bpv.bak`) securely and unlock it with the same passphrase.
Otherwise the app starts with a fresh vault.

### PDF invoices (Typst)

Approved invoices can be downloaded as PDF via [Typst](https://typst.app/). The bundled Typst
binary is **not** committed — `setup.sh` downloads the matching official release binary for
Linux/macOS/Windows into `~/.local/bin` (x86_64 and ARM), adds it to `PATH`, and sets
`TYPST_PATH` for the app. No Rust/cargo is required; if the download fails it falls back to
`cargo install typst-cli` when available. You can also install Typst yourself and put it on
`PATH` or point `TYPST_PATH` at the executable. If Typst isn’t available, the UI shows a clear
error on download.

## Hosted deployment (small group of therapists)

The app also supports hosting for a manually provisioned circle of therapists. Docker Compose starts
Caddy (HTTPS), Authelia (MFA), Redis, and BunnyPsych; each therapist signs in and unlocks their
**own encrypted vault** (`data/vaults/<sha256(user)>.bpv`) with a passphrase that is never stored on
the server. The operator only hosts ciphertext.

```bash
git clone https://codeberg.org/kadar_akos/bunnypsych.git
cd bunnypsych
./deploy/deploy.sh
```

See [docs/hosted-deployment.md](docs/hosted-deployment.md) for DNS, Google OAuth redirect setup,
Authelia account creation, encrypted restic backups, and the §203 StGB / DSGVO compliance checklist.

## Quick start (workflow)

The default vault starts with a mock calendar layer so the demo works without credentials.

1. Open **Overview / Sync calendars**, pick a calendar and date range.
2. Click **Fetch events** to run the layer’s title patterns.
3. Uncheck anything you do not want to bill, then click **Ingest selected**.
4. Open **Inbox** to create/link clients and resolve ambiguous nicknames.
5. Open **Invoices**, pick a period, **Generate draft invoices**, fill any missing required
   details (seller/client/tax/VAT note) if prompted, then **Approve** and **Download PDF**.

## How it works

- **Encrypted vault.** Locally everything lives in a single AES-256-GCM encrypted JSON file
  (`data/vault.bpv`), rewritten atomically with an encrypted backup on every save. In hosted mode
  each authenticated user gets their own isolated vault under `data/vaults/`. No plaintext database,
  no third-party cloud.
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
