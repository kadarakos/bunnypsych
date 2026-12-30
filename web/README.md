# BunnyPsych in the browser

A static site that turns calendar sessions into invoices. All data stays in the user's browser,
encrypted with their passphrase. There is no backend.

```mermaid
flowchart LR
  Google[Google Calendar] -- read-only --> App[App in the browser]
  App <-- encrypted --> DB[(IndexedDB)]
  App --> PDF[Invoice PDF]
  App --> Mail[Pre-filled email]
  App <--> Backup[Encrypted backup file]
```

## Run it

Needs Node 22 or later.

```bash
cd web
npm install
npm run dev
```

| Command | What it does |
|---|---|
| `npm test` | Unit tests |
| `npm run check` | Type checks |
| `npm run e2e` | Browser tests of the production build, using your installed Chrome |
| `npm run build` | Writes the site to `dist/` |

## Connect Google Calendar

One person does this once for the whole site. Without it, only the demo calendar works.

1. In the [Google Cloud Console](https://console.cloud.google.com/), create a project and enable the
   **Google Calendar API**.
2. Set up the OAuth consent screen as **External**, add the scope
   `https://www.googleapis.com/auth/calendar.readonly`, and add each person's Google address as a test
   user.
3. Create an OAuth client ID of type **Web application**. Under **Authorized JavaScript origins**, add
   `http://localhost:5173` and the site's address, without a path. No redirect URI is needed.
4. Copy `.env.example` to `.env`, fill in the client ID and build again. Ignore the client secret.

People see an "unverified app" warning when they connect, unless the app goes through Google's review.

## Hosting

Upload `dist/` to any static host with HTTPS. The PDF compiler is a 28 MB file, which is over the
per-file limit of some hosts, such as Cloudflare Pages (25 MB). It is downloaded only when someone
makes a PDF.

## Security

- The vault is encrypted with AES-256-GCM, with a key derived from the passphrase by scrypt. Only the
  encrypted file is stored.
- The Google token is kept in memory and is gone after a reload or lock. Nothing stores it.
- The built page has a content security policy that allows connections only to the site and Google.
- The vault locks after 15 minutes without activity.
- Whoever controls the hosting could still publish a changed app that steals passphrases, so protect
  that account. Malware or an unlocked computer are not covered either.
- Clearing browser data deletes the vault, and Safari may do so after a week without a visit. Backups
  matter.

## Vaults from the Streamlit app

Choose **Open a vault file or backup** on the first screen and pick `data/vault.bpv`. The Google login
and client secret in it are dropped. Vaults saved here are not meant to be opened by the Streamlit app.

## Layout

| Path | Contents |
|---|---|
| `src/lib/core/` | Models and rules, without browser or network access apart from Web Crypto |
| `src/lib/platform/` | Storage, Google Calendar, PDFs and downloads |
| `src/lib/session.svelte.ts` | The unlocked vault, and the only place that changes and saves it |
| `src/lib/ui/` | Screens |
