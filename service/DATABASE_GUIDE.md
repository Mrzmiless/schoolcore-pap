# Personal guide: the SchoolCore database

## Where is the file?

The app uses **SQLite**. The active database is, by default, at:

```text
service/database/schoolcore.db
```

On your computer, the full path is:

```text
C:\Users\DárioRaimundoVaz\schoolcore-pap\service\database\schoolcore.db
```

The file stores accounts, preferences, posts, sessions, and login limits. SQLite is part of Python: **you do not need to start MySQL to use the app**.

Data is organized into separate tables: `users` (accounts), `preferences` (each account's settings), `sessions` (sessions), `posts` (posts), and `login_rate_limits` (login limits). The new file starts empty.

The file and the `database` folder are excluded from Git because they contain private data. Do not publish them or send them to other people. During a write, an auxiliary file may appear temporarily next to the `.db`; do not delete it while the app is running.

## Starting the app

In PowerShell:

```powershell
cd "C:\Users\DárioRaimundoVaz\schoolcore-pap\service"
.\.venv\Scripts\Activate.ps1
python launch.py serve
```

Keep the terminal open. To stop the app, press **Ctrl+C** in that terminal. On your phone, use the address configured in `APP_ORIGIN` in `service/.env`.

**Do not run `python launch.py init-db` for your existing database.** That command is only for creating a new database and refuses to replace an existing file.

## Creating an account

In the `service` folder, with the virtual environment active, run:

```powershell
python .\create_user.py
```

The program asks for the account data and the password twice. The password is not displayed while you type and is stored as a hash, not as plain text. You can also use `python .\launch.py create-user`. Create an account with the `admin` role first if you need to publish.

## How to check whether it exists

In the `service` folder, run:

```powershell
Test-Path .\database\schoolcore.db
```

`True` means the file exists. If it does not exist, **do not create another one over it or delete files**: confirm whether `SQLITE_PATH` in `.env` points to another location or restore a backup.

## Backups

Make regular backups and keep them in a private location separate from the project. The backup contains personal data and password hashes.

1. Stop the app with `Ctrl+C` and confirm that no other instances are using it.
2. Check that no `schoolcore.db-journal` file was left next to the database. If it exists, do not delete it or copy only the `.db`; ask for help to verify recovery.
3. In the `service` folder, create a copy with a different name:

```powershell
$backup = Join-Path $env:USERPROFILE ("Desktop\schoolcore-backup-{0}.db" -f (Get-Date -Format "yyyyMMdd-HHmmss"))
if (Test-Path $backup) { throw "The backup already exists; choose another name." }
Copy-Item -LiteralPath .\database\schoolcore.db -Destination $backup
```

Keep the copy in a safe place and test recovery first in a separate folder. Do not replace the active database without confirming which copy is correct.

## What about the previous MySQL database?

The previous database was kept unchanged, but its data was not imported into the new SQLite database. New changes are stored only in the SQLite file: the MySQL database **is not an up-to-date copy**.

## If something fails

- **The app says the database is unavailable:** confirm that the file exists and that you have permission to open it and write to the `database` folder.
- **Port 8080 is in use:** another instance may be running. Close it before starting another.
- **403 error:** confirm that `APP_ORIGIN` in `.env` exactly matches the address used in the browser.
- **The phone cannot connect:** confirm that the app is running and that the phone is connected to the Tailscale network.

SQLite is convenient for a small app on one computer, but it allows only one writer at a time. Before school-wide use with many accesses, load, backups, and security must be tested. The app is not production-ready yet.
