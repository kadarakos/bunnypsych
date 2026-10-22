# Decision Log

Status values: **Open**, **Assumed**, **Decided**.

## Must decide before implementation

| # | Decision | Status | Notes |
|---|---|---|---|
| 1 | Invoicing jurisdiction and compliance | **Open** | Country, currency, VAT status, invoice language. Is this internal bookkeeping or must it satisfy NAV / e-invoicing / accountant requirements? If compliance is required, integrate an invoicing provider instead of hand-rolled PDFs. |
| 2 | Proton setup | **Open** | Paid plan with Bridge installed? Which From address should drafts use? Or is `.eml` export the primary POC path? |
| 3 | Google access method | **Open** | Service account recommended; OAuth desktop as fallback. Which calendar ID(s)? Provide 2–3 anonymized event samples. |
| 4 | Billing rules | **Open** | Flat fee vs hourly, default amount, currency, session length, late-cancellation/no-show policy, per-session exclusion at invoice time. |
| 5 | Client invoice fields | **Open** | Legal name + billing address required, or name + email enough? Tax ID ever needed? |

## Assumed defaults

| Area | Assumption |
|---|---|
| Users / devices | One therapist, one Windows machine, one app instance |
| UI language | English |
| Timezone | `Europe/Budapest` |
| Calendars | One calendar |
| Currency / VAT | EUR, 0% VAT with a configurable note |
| Bank details | IBAN and BIC on the practice profile, shown on invoices |
| Rate model | Two rates: Full and Sliding scale; practice defaults with optional per-client overrides |
| Invoice cadence | One invoice per client per month, generated on demand |
| Session adjustments | Manual billable toggle with reason; custom line items deferred |
| Invoice corrections | Approved invoices immutable; void + reissue |
| Mail | Proton Bridge primary, `.eml` fallback, never auto-send |
| Google auth | Service account with calendar shared to it |
| App unlock | Passphrase prompt on launch, no saved password |
| PDF storage | Generated on demand; no persistent unencrypted PDFs |
| Python | Latest stable version supported by the full stack, managed by `uv` |
| Storage | Single encrypted JSON vault, rewritten atomically on save |

## Technical decisions

| # | Decision | Status | Rationale |
|---|---|---|---|
| T1 | Streamlit only, no separate API server | **Decided** | Matches the POC goal of minimal moving parts. |
| T2 | Whole-file AES-256-GCM JSON vault | **Decided** | Simple, auditable, sufficient at this scale. Revisit with SQLCipher if data grows. |
| T3 | scrypt KDF, random salt, new nonce per save | **Decided** | Strong passphrase-based encryption without external key management. |
| T4 | Atomic write plus encrypted `.bak` | **Decided** | Prevents corrupt vaults and gives a recovery path. |
| T5 | Service account preferred for Google | **Decided** | Avoids OAuth testing refresh-token expiry; no consent screen for one user. |
| T6 | Proton drafts via Bridge IMAP APPEND | **Decided** | Proton has no public personal-mail API; Bridge is the supported local path. |
| T7 | `.eml` fallback for mail | **Decided** | Keeps the POC demoable without Bridge. |
| T8 | Number assigned at approval, not draft creation | **Decided** | Abandoned drafts do not consume numbers; approved invoices are immutable. |
| T9 | Recurring-series mapping for collisions | **Decided** | Strongest available signal when only a nickname is present. |
| T10 | No automatic alias creation on manual link | **Decided** | Prevents silently creating colliding aliases. |
| T11 | PDFs regenerated from invoice snapshot | **Decided** | Avoids storing unencrypted PII; snapshots keep output deterministic. |
| T12 | Single shared vault resource with a lock | **Decided** | Prevents last-write-wins data loss across Streamlit tabs. |

## Deferred / future

- Multi-user and role-based access
- Credit notes and invoice corrections beyond void-and-reissue
- Custom adjustment line items in the UI (schema already supports them)
- Hourly billing mode
- Automatic sent-status detection
- Accounting / NAV / e-invoicing integration
- Payment collection and reminders
- Client portal, mobile app, therapy notes
- Encrypted PDF archive and CSV export for the accountant
- Keyring integration for secrets
