# Google Calendar setup

BunnyPsych uses a read-only Google OAuth login. The app never writes to the calendar. This walkthrough
is for the local, single-user setup this POC targets.

## 1. Create the OAuth client

1. Open the [Google Cloud Console](https://console.cloud.google.com/).
2. Create (or pick) a project.
3. Go to **APIs & Services → Library**, search for **Google Calendar API**, and enable it.
4. Go to **APIs & Services → OAuth consent screen**:
   - User type: **External** for a normal Gmail account.
   - Fill in the app name and support email.
   - Add the scopes `openid`, `email`, and `https://www.googleapis.com/auth/calendar.readonly`.
   - While the app is in **Testing**, add your own Google account under **Test users**.
5. Go to **APIs & Services → Credentials → Create credentials → OAuth client ID**.
6. Application type: **Web application**.
7. Under **Authorized redirect URIs**, add the exact URI shown in
   **Settings → Calendar → OAuth client settings**, for example:
   `http://127.0.0.1:8501/`
8. Copy the client ID and client secret.

## 2. Connect the account

1. Start the app: `uv run streamlit run app.py`.
2. Open **Settings → Calendar**.
3. Paste the client ID and client secret into **OAuth client settings** and save.
4. Click **Connect Google account**.
5. Click **Open Google consent page**, choose the account, and approve the read-only calendar
   access.
6. Google redirects back to the app. Unlock the vault if prompted; the app exchanges the code and
   stores the tokens in the encrypted vault.

If the browser lands on a different host or port, the redirect URI must match exactly. Update both
the value in the app and the value registered in Google Cloud.

## 3. Add calendar layers and patterns

1. In **Settings → Calendar → Add a calendar layer**, choose **Google Calendar**.
2. Click **Load Google calendars**, then pick the sub-calendar you use for sessions.
3. Enter a pattern, for example:

   ```text
   Session with (nickname).
   ```

   `(nickname)` is the only placeholder. Everything else is literal text. Matching is
   case-insensitive and whitespace-normalised, and the whole title must match. Patterns are tried
   in order; the first match wins.
4. Use **Try a title** to verify the pattern before saving. For example, `Session with Anna.`
   should show `nickname = Anna`.
5. Add the layer. If you are replacing the demo, remove or disable the default **Mock practice
   calendar** layer so its fixture events do not mix with real sessions.
6. Go to **Overview** and click **Fetch events**.

Events that match no pattern are skipped. Events that match but also hit the ignore-title regex
are stored as `ignored` so they do not silently disappear.

## Testing-mode caveat

While the OAuth consent screen is in **Testing**, Google may expire refresh tokens after about
seven days. If syncing suddenly asks you to reconnect, reconnect the account or publish the OAuth
app. Publishing an app that uses sensitive scopes may require Google verification depending on
the account type. The service-account alternative avoids the testing-mode expiry but is a different
setup (share the calendar with the service account instead of logging in as the user).

## Revoking access

**Disconnect** in Settings removes the tokens from the vault. To revoke the grant at Google as well,
open <https://myaccount.google.com/permissions> and remove the app.
