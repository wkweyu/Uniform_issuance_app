# Local development and deployment

## Windows local setup

Use Python 3.12 (the version used by the project Docker image) and a local MySQL
instance or a separate development database. Do not point local runs or tests at
production.

From the repository root in PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

Edit `.env` with the connection details for a **development-only** MySQL
database, and set `SECRET_KEY` to a generated value:

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

The app loads `.env` from the repository root. Never copy production database
credentials or a production connection URI into this file. Local development
uses a separate MySQL account that is granted access only to the local
development database.

### Initialize a blank database and create a login

1. Create a dedicated local MySQL database and user. Open an elevated
   PowerShell window or MySQL client and connect to your **local** MySQL
   server:

```powershell
mysql.exe --host=127.0.0.1 --user=root --password
```

At the MySQL prompt, replace the example password with a new password used
only by this local database account:

```sql
CREATE DATABASE schoolmngt_local CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'uniform_local'@'127.0.0.1' IDENTIFIED BY 'REPLACE_WITH_A_NEW_LOCAL_ONLY_PASSWORD';
GRANT ALL PRIVILEGES ON schoolmngt_local.* TO 'uniform_local'@'127.0.0.1';
FLUSH PRIVILEGES;
SELECT VERSION(), @@hostname, @@port, @@server_id;
```

For MySQL, also query its server UUID:

```sql
SELECT @@server_uuid;
```

MariaDB does not provide `@@server_uuid`; record its hostname and server ID
instead. Do not copy identity values from the live/production server.

2. In the repository root, edit the ignored `.env` file and set the following
values. Use the same new local-only password from step 1 for `DB_PASSWORD`.
Leave `SQLALCHEMY_DATABASE_URI` unset/commented so the app constructs it from
these settings.

```dotenv
APP_ENV=development
DB_HOST=127.0.0.1
DB_PORT=3306
DB_USER=uniform_local
DB_PASSWORD=REPLACE_WITH_A_NEW_LOCAL_ONLY_PASSWORD
DB_NAME=schoolmngt_local
LOCAL_DB_HOST=127.0.0.1
LOCAL_DB_PORT=3306
LOCAL_DB_NAME=schoolmngt_local
LOCAL_DB_USER=uniform_local
LOCAL_DB_SERVER_UUID=
LOCAL_DB_SERVER_ID=PASTE_LOCAL_MARIADB_SERVER_ID
LOCAL_DB_SERVER_HOSTNAME=PASTE_LOCAL_MARIADB_HOSTNAME
ALLOW_LOCAL_BOOTSTRAP=true
```

For MySQL, set `LOCAL_DB_SERVER_UUID` to the local result and leave
`LOCAL_DB_SERVER_ID` and `LOCAL_DB_SERVER_HOSTNAME` blank. For MariaDB, set the
local server ID and hostname and leave `LOCAL_DB_SERVER_UUID` blank. Exactly
one identity mode is required.

Set a local `SECRET_KEY` as described above. If you already have `.env`, edit
it rather than overwriting it. The `.env.example` bootstrap opt-in is
deliberately `false`; explicitly set it to `true` only in your ignored local
`.env` when you intend to run the bootstrap. The script requires the explicit
approved host, port, database, user, and server identity to agree with the
actual application URI. The identity is the MySQL server UUID, or the MariaDB
server ID and hostname. A read-only schema preflight also requires the
`schools`, `users`, `school_settings`, and `user_module_access` migrations, a
`users.pwd` column wide enough for the current hash, and single-column unique
indexes on `schools.code` and `users.username`.

3. Check and apply the schema/migrations against this disposable local
   database:

```powershell
python migrate_db.py --status
python migrate_db.py --inspect
python migrate_db.py
```

Both inspection commands are read-only and do not create migration journal
tables. If migration reports an error, stop and resolve it before creating
accounts. Never use an existing production database or production credentials
for local migrations.

4. Create the local school and administrator. The login page does not register
   users:

```powershell
python scripts\create_local_admin.py
```

The command refuses to proceed unless all safeguards pass: local development
mode and explicit opt-in; no Render or known hosted-production markers; a
MySQL/PyMySQL URI whose host, port, database, and user exactly match the
explicit approved local values; a database name ending in `_local`, `_dev`, or
`_test`; and a live connection whose TCP peer is loopback and whose selected
database, server port, and server UUID match the approved local MySQL instance.
It then asks you to type a confirmation string naming the school code,
database, host, port, and pinned server identity. No database rows are written
before that exact confirmation.

The script creates the school, matching school settings, and a school admin
using the application's password hash helper and `TA=1` role convention. It
grants that admin the application's configured modules. These records and
grants are created in one transaction. It is a standalone utility; it is not
imported or run by `app.py`, the Procfile, or the Docker startup command.

Use the school code, username, and password you entered on the login page. The
password is entered through a hidden prompt, never placed in shell history, and
stored as a hash.

After logging in, open **Admin Settings → Manage Term Dates** and add the
school's current term with its year, start date, and end date. The date range
must include today for the dashboard to recognize an active term. Migration
062 repairs older schemas that named the term field `term` instead of
`term_number`; it preserves existing values when present. Migration 063 makes
that legacy field optional so new term records can be saved using
`term_number`.

Open **Admin Settings → Manage Academic Years** to configure the school's
academic year using its actual start and end dates, then set the correct year
as current. Do not assume the calendar year if the school follows different
dates. The existing schema has a globally unique academic-year number, so a
year already used by another school cannot be created for this school; this
setup page preserves that constraint and reports the conflict instead of
changing the database schema.

If the local bootstrap administrator password is unknown, run:

```powershell
.\\.venv\\Scripts\\python.exe scripts\\reset_local_admin_password.py
```

The command is allowed only for the explicitly approved local test database,
prompts for the new password, and requires confirmation of the exact database
and server identity before changing the `S01` / `Admin` account. It does not
change production credentials or database records.

#### Testing student admission

Create an academic year and a class for the school before opening **Admit
Student**. The admission form requires a class that belongs to an academic
year. You may enter a unique admission number (up to 20 characters) or leave
the field blank to generate the next number. Automatic generation uses the
highest all-numeric admission number already assigned to that school plus one;
it does not infer a starting number from IDs such as `2026/010`. If the school
has no numeric admission number yet, enter the first numeric ID manually to
seed the sequence. Imported IDs from CSV and legacy data are preserved as
provided. The app admits students directly rather than using a separate
applicant-approval workflow. Student, optional guardian, and class allocations
are written together.

Migrations 064–068 repair the fresh-install student fields, align admission
number collations used by student and guardian/allocation joins, and create the
tenant-scoped student subject enrollment table required by profile pages.
Migration 068 also normalizes the subject display-name field for older schemas.
After running them, verify the student appears in **Students**, open their
profile, and print the admission form. Use clearly marked test admission
numbers and remove only test records when cleaning up a disposable local
database.

#### If a check fails or the command is interrupted

- **A safety check fails:** the command stops before writes. Do not remove
  safeguards. Verify `APP_ENV`, the explicit local settings, URI consistency,
  local server UUID, and that no Render/production environment variables are
  present.
- **Connection or SQL operation fails:** the transaction is rolled back. Read
  the sanitized error, check the migration status and local database user's
  grants, fix the local issue, and rerun. Do not switch `.env` to production
  credentials.
- **The process stops unexpectedly:** closing the connection before commit
  causes the uncommitted transaction to roll back. If it stops after commit but
  before printing success, inspect the local database for the school code,
  username, school settings, and module grants, or try the normal login before
  rerunning. The bootstrap rejects duplicate school codes and usernames; it
  does not automatically delete or repair records.
- **The wrong school or user was committed:** do not manually delete records
  while the app is running. Take a local backup first, then use an explicit
  reviewed SQL cleanup scoped to that local school and its tenant ID.

Start the app:

```powershell
python app.py
```

Open <http://127.0.0.1:5000>. The `/health` endpoint checks database
connectivity at <http://127.0.0.1:5000/health>.

## Running tests

```powershell
python -m pytest
```

Pytest uses `tests/` as its collection root; this avoids collecting the
duplicate nested checkout. The shared test fixture configures SQLite in memory,
overrides raw MySQL settings with a non-service local port, and stubs the
per-user module-access lookup. Other tests mock database access as needed, so
the suite does not require MySQL and does not validate your MySQL schema or the
user-module permission query. A passing test suite is not a substitute for
exercising the application against a disposable MySQL development database.

## Database migrations

The migration runner reads connection settings from `.env`. Both inspection
commands are read-only; they do not create migration-journal tables or execute
schema changes:

```powershell
python migrate_db.py --status
python migrate_db.py --inspect
```

`--status` lists migration-history states. `--inspect` additionally reports
the connected server/database identity and the current tables, columns,
indexes, foreign keys, and migration history. It never prints connection
credentials. Review the report before running a migration.

The migration runner is intentionally disabled unless local use is explicitly
approved. For a local run, set `ALLOW_LOCAL_MIGRATIONS=true`,
`APP_ENV=development`, and configure `LOCAL_DB_HOST`, `LOCAL_DB_PORT`,
`LOCAL_DB_NAME`, `LOCAL_DB_USER`, `LOCAL_DB_SERVER_ID`, and
`LOCAL_DB_SERVER_HOSTNAME` to match the actual local MariaDB instance. The
database name must end in `_local`, `_dev`, or `_test`. The runner compares
these settings with the actual connected server, schema, and TCP peer before
it executes migration statements. Hosted and production environments are
rejected before a database connection is attempted.

The runner refuses to adopt an existing database without verifiable migration
history, refuses changed or missing applied migrations, and serializes
concurrent migration processes with a MariaDB advisory lock. MariaDB/MySQL
DDL may commit statement-by-statement: after an error, inspect the database
again and resolve the first failed migration before rerunning. Do not drop
tables or manually mark a migration as applied. The inspection output is an
actual-schema and journal inventory; it is not yet an automatic structural
comparison against the fresh-install baseline, so ambiguous adoption requires
manual review.
See [DEPLOYMENT_GUIDE.md](./DEPLOYMENT_GUIDE.md) for deployment procedures.

### Isolated MariaDB integration-test database

The normal development account may be limited to `schoolmngt_local` and should
not receive global privileges. Have a MariaDB administrator provision a
separate database and narrowly scoped test account. First connect to the
confirmed local MariaDB server and verify its identity and that the target
database is absent:

```powershell
mysql.exe --host=127.0.0.1 --port=3306 --user=root --password
```

At the MariaDB prompt, verify the host/server identity, then check for an
existing schema. Do not continue if the host/port are not the local server or
if this query returns a row:

```sql
SELECT @@hostname, @@port, @@server_id, VERSION();
SELECT SCHEMA_NAME
FROM information_schema.SCHEMATA
WHERE SCHEMA_NAME = 'schoolmngt_migration_repair_202606_test';
```

Only when the server is confirmed local and the schema query returns no rows,
create the isolated database and account. Replace the password with a new,
random local-only secret. The grants are limited to this one schema; do not
grant global privileges to the regular development account:

```sql
CREATE DATABASE schoolmngt_migration_repair_202606_test
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'uniform_migration_test'@'127.0.0.1'
  IDENTIFIED BY 'REPLACE_WITH_A_NEW_RANDOM_LOCAL_ONLY_SECRET';
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, DROP, INDEX, REFERENCES,
      CREATE VIEW, SHOW VIEW
  ON schoolmngt_migration_repair_202606_test.*
  TO 'uniform_migration_test'@'127.0.0.1';
SHOW GRANTS FOR 'uniform_migration_test'@'127.0.0.1';
```

These are schema-scoped DDL/DML permissions for ordered table, index, foreign
key, view, migration-journal and application test operations. The test account
needs `DROP` for MariaDB `RENAME TABLE` operations (for example, migration 017's
data-preserving rename of `service_records` to `bus_services`); this grant is
limited to the disposable test schema. It does not receive `CREATE DATABASE`,
`GRANT OPTION`, or global privileges. The administrator account is used only
for verified one-time provisioning and schema-scoped grants.

If the test user/database were already created with the earlier grant list,
connect as the administrator and grant only the missing schema-scoped
privilege. The error identifies the matched account as
`uniform_migration_test`@`localhost`; use that host in the grant and `SHOW
GRANTS` check. If your server reports a different authenticated host, grant to
that exact account host instead:

```sql
GRANT DROP ON schoolmngt_migration_repair_202606_test.*
  TO 'uniform_migration_test'@'localhost';
SHOW GRANTS FOR 'uniform_migration_test'@'localhost';
```

Do not grant `DROP` globally or to the regular development account. Revoke
this schema-scoped privilege from the test account after integration testing
if you want to further restrict the disposable account:

```sql
REVOKE DROP ON schoolmngt_migration_repair_202606_test.*
  FROM 'uniform_migration_test'@'localhost';
```

Back in PowerShell, configure the isolated account in the current terminal
session (the password is read without echo), then run the read-only inspection:

```powershell
$env:DB_HOST = '127.0.0.1'
$env:DB_PORT = '3306'
$env:DB_NAME = 'schoolmngt_migration_repair_202606_test'
$env:DB_USER = 'uniform_migration_test'
$securePassword = Read-Host 'Dedicated test database password' -AsSecureString
$env:DB_PASSWORD = [System.Net.NetworkCredential]::new('', $securePassword).Password
python migrate_db.py --inspect
```

Unset these process-level overrides when finished:

```powershell
Remove-Item Env:DB_HOST, Env:DB_PORT, Env:DB_NAME, Env:DB_USER, Env:DB_PASSWORD
```

Do not run the migration runner against `schoolmngt_local` until the original
checksum-matching migration history has been recovered and reviewed. See
[MARIADB_MIGRATION_RECONCILIATION.md](./MARIADB_MIGRATION_RECONCILIATION.md)
for the current read-only findings and unresolved manual decisions.

## GitHub and Render deployment

1. Review `git status` and ensure `.env`, local databases, and database dumps
   are not included in the repository. Provide credentials only through
   Render's environment settings.
2. Push the application source to GitHub. Render's **Build Command** is
   `pip install -r requirements.txt`; its **Start Command** is
   `gunicorn app:app`. The existing `Procfile` declares the same web process.
3. Configure `SECRET_KEY`, `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, and
   `DB_NAME` in the Render service's environment. Set `DB_SSL_CA` if your
   external MySQL provider requires a CA certificate.
4. Use a managed/external MySQL provider reachable from Render. Keep persistent
   production data in that database, not on the Render service filesystem.
   Render deployment does not automatically apply this repository's SQL
   migrations; review and apply them to staging first, then use an approved
   production migration process.
5. After deployment, check `/health` and test login and core workflows against
   staging before directing users to the service.

Never commit secrets or database exports. `.gitignore` prevents new local
environment files, database files, and backup dumps from being added, but it
does not remove files that Git already tracks or erase them from prior commits.
