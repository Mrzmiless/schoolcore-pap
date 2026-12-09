# Personal guide: MySQL in SchoolCore

> **Note:** this guide refers to the previous database. The app's active database is now a SQLite file; see [DATABASE_GUIDE.md](DATABASE_GUIDE.md). The previous MySQL database is not updated by changes made in SQLite.

This guide explains how SchoolCore uses the database and how you can manage it on your Windows computer. It does not contain passwords.

## 1. How it works

- **MySQL Server** is the program that stores the data. On your computer it runs as the Windows service `MySQL84`.
- **SchoolCore** connects to the local MySQL through `127.0.0.1:3306`, using the `schoolcore` user and the `schoolcore` database.
- The app uses **PyMySQL** to communicate with the server. App account passwords are stored as Argon2 hashes, not as plain text.
- The app files and the database are different things: restarting or updating the code should not erase account data.

The main tables are:

| Table | What it stores |
| --- | --- |
| `users` | Accounts, profile data, password hash, and preferences. |
| `sessions` | Login sessions, identified by a token hash and with an expiry date. |
| `posts` | Posts and data used to sort them. |
| `login_rate_limits` | Temporary counters to limit login attempts. |

Each table has indexed columns for queries and a `document` column with the remaining data as JSON. Existing IDs and dates remain compatible.

## 2. Private configuration

This computer's configuration is in `service/.env`. New installations can use `service/config/.env`. Do not keep both files at the same time: the app refuses to choose between them.

The fields used by MySQL are:

```dotenv
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_DATABASE=schoolcore
MYSQL_USER=schoolcore
MYSQL_PASSWORD=<private-password>
```

The value between `<...>` is only an example: use the already configured password, without the `<` and `>` signs. The app also uses `HOST`, `PORT`, and `APP_ORIGIN` for site access; those fields are not the database address.

**Never publish `.env`, share passwords, or put them in commands, screenshots, or commits.** Environment variables already set in the terminal take priority over `.env`. If you change the configuration, restart the app.

## 3. Check and start

In PowerShell, check the MySQL status:

```powershell
Get-Service MySQL84
```

If it is stopped, open PowerShell **as administrator** and run:

```powershell
Start-Service MySQL84
```

Then, in a normal PowerShell, start SchoolCore:

```powershell
cd "C:\Users\DárioRaimundoVaz\schoolcore-pap\service"
.\.venv\Scripts\Activate.ps1
python launch.py serve
```

Keep that terminal open while you use the app. To stop the app, press `Ctrl+C` in that terminal. MySQL is a separate service and keeps running.

On your phone connected to the same Tailscale network, use the address configured in `APP_ORIGIN`. It is currently `http://100.66.237.28:8080`. If the address changes, update the value in `service/.env` and restart the app; do not change `MYSQL_HOST` because of it.

## 4. Query the database without showing personal data

Open the MySQL client. It will ask for the password **without putting it in the command**; use the MySQL user password configured in `.env`, not the app login password:

```powershell
& "C:\Program Files\MySQL\MySQL Server 8.4\bin\mysql.exe" --host=127.0.0.1 --user=schoolcore --password schoolcore
```

Inside the client, you can query only the structure and counts:

```sql
SHOW TABLES;
SELECT COUNT(*) AS accounts FROM users;
SELECT COUNT(*) AS posts FROM posts;
SELECT COUNT(*) AS sessions FROM sessions;
```

Type `exit` to leave. Avoid publishing the contents of `document`: it may contain personal data and password hashes.

## 5. Backups

Make regular MySQL backups and keep them in a protected location, preferably also outside this computer. A SQL dump contains personal data and hashes: do not put it in the project or publish it.

For example, in a normal PowerShell, this command asks for the password and saves the backup to the Desktop:

```powershell
& "C:\Program Files\MySQL\MySQL Server 8.4\bin\mysqldump.exe" --host=127.0.0.1 --user=schoolcore --password --single-transaction --no-tablespaces --skip-triggers --result-file="$env:USERPROFILE\Desktop\schoolcore-backup.sql" schoolcore
```

Confirm that the command finished without error and test recovery **in a separate, empty database**, never over the database in use. Keep several versions: the previous file with the same name is replaced by the command.

## 6. If something fails

- **The app does not start or says the database is unavailable:** confirm that `MySQL84` is running and check the `MYSQL_*` options in `.env`, without sharing them.
- **403 error when saving or signing in:** confirm that `APP_ORIGIN` exactly matches the address used in the browser, including `http` or `https` and the port.
- **The phone does not open the site:** confirm that the app server is running, that the phone is on Tailscale, and that you are using the correct address.
- **You cannot sign in:** confirm the app account credentials. They are not the MySQL user credentials.

## 7. Security

MySQL should remain accessible only locally. Ports 3306 and 33060 do not need to be open to the network for SchoolCore to work: anyone accessing from a phone communicates with the app server on port 8080.

The current HTTP address is for testing on a private network. Before using real data in production, configure HTTPS, `COOKIE_SECURE=true`, `APP_ENV=production`, backups, and a security review. The application is not production-ready yet.
