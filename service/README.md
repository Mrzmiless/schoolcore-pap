# SchoolCore backend (initial phase)

This backend implements authentication, preferences, and school posts. The remaining school features are still under development.

## Code organization

- `launch.py`: compatible entry point for the existing commands.
- `backend/`: FastAPI application, API, pages, authentication, configuration, database, login rate limiting, and commands.
- `frontend/html/`, `frontend/css/`, and `frontend/js/`: separate pages, styles, and scripts, including shared resources.
- `frontend/assets/` and `frontend/pwa/`: images, icons, manifest, and service worker.
- `config/`: example configuration and private `.env` file, ignored by Git.
- `tools/`: development tools, including the isolated load test.
- `tests/`: automated tests.

Only the public CSS and JavaScript directories are served under `/assets/`. Do not put secrets, server code, or user data in those directories. API, page, service worker, and manifest URLs remain unchanged during the migration.

The legacy CSS, with no internal references in the current pages, is preserved in `frontend/css/legacy-style.css` and remains available at `/style.css`; removing it requires checking for external uses.

## Running version and updates

When the server starts, frontend files are read into an in-memory version. Changing, adding, or deleting those files on disk does not change the served version until the process restarts. Python code also requires a restart; the SQLite database and user changes remain persistent and are not part of this copy. Files are served with `Cache-Control: no-store`, so a page refresh after restart requests the new version from the server. A page that is already open keeps the loaded code until it is refreshed; old caches or service workers from previous installations may interfere until they are updated. With multiple processes, restart all of them with the same files to avoid different versions.

On SchoolCore pages, pull down when the content is at the top to show the indicator and refresh the app. Refreshing reloads the page and may discard unsaved forms. In embedded SchoolCore content it refreshes the parent page. GIAE opens outside the app and uses the browser's own refresh. The response to the gesture may vary between browsers and devices.

## Account preferences

In User, the theme, navigation blur, motion, and text size settings are saved automatically to the account. The server validates the options and stores them in the user document; existing accounts without preferences use the normal theme, blur enabled, device motion, and normal text size. The personal theme applies after signing in, including the home page and embedded content; the entry and login screens keep the normal appearance. Preferences are not stored in the device's local storage. If saving fails, the interface informs the user and restores the last confirmed choice.

In User → App settings, the language can be Portuguese (Portugal) or English. The choice applies immediately and is saved to the account, becoming available on other devices. On the login page, the language starts in English and can be changed in the selector; this choice does not change the preference stored in the account. On the welcome page, the interface follows the device language when it is Portuguese and uses English otherwise. Legacy accounts without a stored language use English. The reset settings option also resets the language to English. The external GIAE site keeps the language defined by that service.

## Home page and posts

Home shows a greeting based on local time, the latest post, and a monthly calendar with no events. When opening posts, all authenticated users can view the list; accounts with the `admin` role can create posts with a title and message. Posts are stored in SQLite and displayed as plain text. The list uses a cursor based on date and ID to continue pagination even when new posts arrive; the API still accepts `offset` for older clients. There is still no editing or deletion in the app. Account section and card animations respect the reduced motion option.

## PWA and connection

The app remains installable but requires a connection to the server. The migration service worker removes old caches with the `minha-pwa-v` prefix and does not intercept requests. In existing installations, cleanup only happens when the device is online and receives the update; other caches are not affected. On startup, a splash screen checks the session: if one exists, it goes directly to the account; otherwise, it shows the welcome screen and the Continue button. The transition to login shares the button in compatible browsers, with a fallback animation in the others and no motion when the device requests it.

The PWA requests portrait orientation; on touch devices that ignore this request, a message asks the user to rotate the screen. Zoom remains available to make reading easier; external content, such as GIAE, is controlled by its own site.

## Account security

In User → Security, the current password is required to unlock changes for five minutes, only in the current session. Leaving the section attempts to lock immediately; the server always enforces expiry. Email changes are immediate and do not yet have email verification. The new password must be between 12 and 256 characters; changing it invalidates all sessions, including the current one. Reauthentication attempt limiting is applied both by IP and by account. The ID, email, and phone number are hidden by default with a blur effect; this prevents visual exposure but is not protection against someone who already has access to the session. Passkeys and account recovery are not implemented yet.

## Lunch and GIAE

Tapping **Lunch** opens `https://giae.aeb.pt/` in a new tab or in the browser, depending on the device. SchoolCore keeps the previous page open; when you close GIAE or return to the app, you can continue where you were, as long as the system has not unloaded the app. Sign-in is done directly in GIAE: SchoolCore does not collect or store the credentials and does not log in automatically. The session depends on GIAE's rules and the browser; ending the SchoolCore session does not necessarily end the GIAE session.

## Local development

Install Python. SQLite is already part of Python; no database server is needed to run the app. In the `service` folder:

```bash
python -m venv .venv
# Activate the virtual environment: Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
```

Copy `config/.env.example` to `config/.env` and adjust the access origin. `SQLITE_PATH` defaults to `database/schoolcore.db`, relative to the `service` folder. Do not publish the `.env` or the database file: both may contain sensitive data. In a **new, empty** installation, initialize the database once, create an account, and start the server:

```bash
python launch.py init-db
python create_user.py
python launch.py serve
```

`init-db` refuses to replace an existing file. Do not use it to recreate a database that already contains data. To create more accounts, use `python create_user.py` or `python launch.py create-user`; both use the same SQLite file.

In previous installations, the `service/.env` file is still accepted when `service/config/.env` does not exist. To migrate, move the old file to `service/config/.env`, without replacing it if another one already exists. If both exist, the server and the load test refuse to choose automatically; confirm which one you should keep before continuing. Environment variables that are already set still take priority over the values in the file.

By default the server uses port 8080. The creation command asks for username, first name, last name, email, phone, year, class, role, date of birth, and password. Email, phone, year, and class are optional; leave the answer empty if they do not apply. The year is stored as a number, the phone as text, and the password as an Argon2 hash. The account starts active, with onboarding incomplete. Usernames are unique and case-sensitive. To test on another device, set `HOST=0.0.0.0` and `APP_ORIGIN` to the exact access address; PWA installation requires HTTPS or localhost.

The SQLite tables store fields in their own columns: `users`, `preferences`, `sessions`, `posts`, and `login_rate_limits`. Preferences and sessions belong to their account through foreign keys. The file and any associated temporary files are outside Git. For commands and backups, see [DATABASE_GUIDE.md](DATABASE_GUIDE.md).

If login says the session could not be saved, check that the browser allows cookies and that access uses HTTPS. For isolated local tests over HTTP, set `COOKIE_SECURE=false`; never use that option with real data or on an insecure network.

Legacy accounts without a role or status are treated as active students; without the onboarding complete flag, they see it on their next visit. Accounts with `is_active: false` or an invalid role cannot sign in or keep a session. There are still no role-specific features or additional permissions, nor a mandatory password change on first login.

## Production

This is a development base, **not production-ready**. Before using real data, configure HTTPS, `APP_ENV=production`, `COOKIE_SECURE=true`, `APP_ORIGIN` with the public HTTPS origin, appropriate permissions on the SQLite file, and backups. With `APP_ENV=production`, startup rejects non-HTTPS origins and cookies without the secure option; this check does not replace a full security review. New sessions are stored in SQLite and expire 30 days after login; `GET /api/me` checks the session and `POST /api/logout` ends it. SQLite allows only one writer at a time; evaluate capacity in an isolated environment before increasing the number of users or processes.

Login limits requests per IP address to 15 per fixed 5-minute window, shared between processes through SQLite. This includes successful requests; users behind the same IP share the limit. The protection does not prevent distributed attacks and does not replace rate limiting at the proxy/firewall. The server does not trust client-supplied IP headers; behind a proxy, all requests may count as the same IP. Configure IP rate limiting on the trusted proxy before putting the service into production.

A credential from an old database was previously in the code and Git history: confirm that it has been **changed or revoked**. Removing the credential from the code does not remove it from history. By application choice, login reveals whether a username belongs to a disabled account; this makes account enumeration easier.

Account policies, password recovery, auditing, backups, security and load testing, and an additional review of the CSP policy (which still allows inline styles) are still missing. Use HTTPS also between the proxy and the service when appropriate. PWA installation and persistent sessions depend on the browser and its settings.

## Tests

```bash
pip install -r requirements-test.txt
python -m unittest discover -s tests
# Optional, with Node.js installed: PWA and interface tests
node --test tests/*.js
```

## Local load test

The test creates temporary accounts in a separate database, simulates login, authenticated requests to `/api/me`, and logout, and reports response times, HTTP status codes, and requests per second. Do not run the test against the production server or database: this test can consume CPU, memory, and connections and must run in an isolated environment. The file name must end in `_loadtest.db`, but that alone does not guarantee that the server is isolated.

Install `requirements-test.txt`. In a PowerShell terminal in the `service` folder, create a new test SQLite database and start a separate instance:

```powershell
$env:SQLITE_PATH = 'database/schoolcore_loadtest.db'
$env:HOST = '127.0.0.1'
$env:PORT = '8081'
$env:APP_ORIGIN = 'http://127.0.0.1:8081'
$env:COOKIE_SECURE = 'false'
python launch.py init-db
python launch.py serve
```

In another terminal, with the virtual environment active and in the `service` folder, run:

```powershell
python -m tools.load_test --database database/schoolcore_loadtest.db --confirm-test-db --url http://127.0.0.1:8081 --users 5 --concurrency 5 --requests 5
```

The server and the script must use the same test database and the same origin. In the script terminal, do not set `SQLITE_PATH` to the test file: it is specified by `--database`, and the tool refuses to operate on the active database configured in that terminal. `--users` sets the number of accounts, `--concurrency` the maximum number of simultaneous users, and `--requests` the number of `/api/me` requests per user. The report includes error responses; p95 and p99 are percentiles of the request times that received an HTTP response. Duration and throughput do not include account creation or cleanup.

The normal limit of 15 logins per IP in each 5-minute window remains active, including logins from previous runs. A `429` means the limit was reached, not necessarily that the server is overloaded. To test larger loads without changing the protection, clients with different IPs are needed; do not forge IP headers. Do not use this instance with real users: for HTTP the secure cookie is disabled.

The script removes only the accounts from its own run and their sessions, even on a normal error or interruption by Ctrl+C. A forced stop, power failure, or connection failure may prevent cleanup. Keep the run ID shown at the start; to repeat cleanup, with the same test file:

```powershell
python -m tools.load_test --database database/schoolcore_loadtest.db --confirm-test-db --cleanup-run RUN_ID
```

The test database, indexes, and temporary login rate-limit records remain; expired records are removed gradually during logins. The script never deletes the entire database or other users' limits. The `$env:` variables changed in the first terminal remain in that session; close it or remove them before starting the normal server again.
