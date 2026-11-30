# SAMS Accounts Core: implementation notes

**Owner:** Njoya Medin Praise (Technical Lead, Database and Core Authentication)
**Branch:** `feature/accounts-core` · **Status:** ready for review by Lum before merging into `main`
**Stack:** Django 5.2 LTS · PostgreSQL 16 (15+ required by the approved design) · psycopg 3

## Deliverables at a glance

| Deliverable (task sheet) | Status | Where |
|---|---|---|
| Custom User model | Done | [`accounts/models.py`](../accounts/models.py), `User` |
| Roles FARMER, BUYER, ADMIN | Done, enforced in Django **and** by a database CHECK constraint | `Role` in `accounts/models.py` |
| FarmerProfile and BuyerProfile | Done | `accounts/models.py`, created with the user by [`accounts/services.py`](../accounts/services.py) |
| PostgreSQL configuration | Done, read from `.env` | [`config/settings.py`](../config/settings.py), [`.env.example`](../.env.example) |
| Models in Django Admin | Done | [`accounts/admin.py`](../accounts/admin.py) · screenshots in [`docs/evidence/screenshots/`](evidence/screenshots/) |
| Database configuration evidence | Done | [`docs/evidence/`](evidence/) (migrations, generated SQL, live PostgreSQL tables, test run) |
| How roles control access | Done (section 3) + code | [`accounts/permissions.py`](../accounts/permissions.py) |
| Dependencies and issues | Done (sections 6–7) | this file |
| Tests | **20 tests pass on PostgreSQL** | [`accounts/tests.py`](../accounts/tests.py), [`evidence/04_test_run.txt`](evidence/04_test_run.txt) |

---

## 1. What was built

```
config/                     Django project (settings, urls, wsgi/asgi)
accounts/                   Core app shared by all modules
  models.py                 User, FarmerProfile, BuyerProfile, Role, BuyerType
  managers.py               UserManager: e-mail login, role always required
  services.py               register_farmer / register_buyer (user + profile in one transaction)
  permissions.py            role_required, FarmerRequiredMixin, BuyerRequiredMixin, FarmerOwnedQuerysetMixin
  admin.py                  Admin screens for users and both profiles
  migrations/0001_initial.py
  management/commands/seed_demo_accounts.py
  tests.py                  20 tests (run on PostgreSQL)
docs/ACCOUNTS_CORE.md       this file
docs/evidence/              database evidence and Django Admin screenshots
```

## 2. How the code follows the approved database design

Table and column names match the Member 3 data dictionary exactly (`db_table`, `db_column`), so the code, the ERD and the data dictionary agree.

| Approved design (`users`) | Django field | Notes |
|---|---|---|
| `user_id` BIGINT PK identity | `BigAutoField(primary_key=True)` | |
| `email` VARCHAR(254) UNIQUE | `EmailField(unique=True)` | login name; lower-cased on save |
| `password_hash` VARCHAR(128) | `password` (`db_column="password_hash"`) | salted PBKDF2 hash; plain passwords never stored |
| `first_name`, `last_name` VARCHAR(100) | `CharField(100)` | |
| `phone_number` VARCHAR(20) UNIQUE NULL | `CharField(20, unique, null)` | blank is stored as NULL so many users can have no phone |
| `role` CHECK IN (FARMER, BUYER, ADMIN) | `CharField(choices=Role)` + `CheckConstraint chk_users_role` | |
| `is_active` DEFAULT TRUE | `BooleanField(default=True, db_default=True)` | deactivate, never delete |
| `date_joined`, `last_login` | `DateTimeField` | `last_login` inherited from Django |

`farmer_profiles` (`farmer_id`, `user_id` UNIQUE, `display_name`, `region`, `town`, `bio`, timestamps) and `buyer_profiles` (`buyer_id`, `user_id` UNIQUE, `buyer_type` default INDIVIDUAL, `business_name`, `default_delivery_address`, `town`, timestamps, `chk_buyer_business_name`) follow the design the same way. See [`evidence/03_postgresql_tables_and_data.txt`](evidence/03_postgresql_tables_and_data.txt) for the tables as they exist in PostgreSQL.

Business rules implemented here:
- **BR-01** One role per account; a FARMER has exactly one farmer profile and a BUYER one buyer profile. Enforced by the one-to-one link, by validation, and by `register_farmer` / `register_buyer`, which create the user and profile in one transaction.
- **BR-04** Ownership filtering helper for later modules (`FarmerOwnedQuerysetMixin`).
- **BR-20** Accounts are never deleted: links use `on_delete=PROTECT`, and the admin has no Delete button or bulk delete.

## 3. How the account roles control system access

Every signed-in person has exactly **one role**. It is stored in `users.role`, and the database refuses any value other than FARMER, BUYER or ADMIN. Access is checked at two levels, as in the approved design (Member 3, section 1.4):

1. **Role: may this kind of user use the feature at all?**
   Views are protected with `@farmer_required`, `@buyer_required`, `@admin_required`, `@role_required(...)` or the matching class mixins in `accounts/permissions.py`.
   - Not signed in → redirected to the login page.
   - Wrong role, or account deactivated → **403 Forbidden**.
   - Examples: only a BUYER can place an order; only a FARMER can open farm, stock, sales and finance screens; a public visitor can only browse listings and register.
2. **Ownership: which records may this user see?**
   Farmer screens use `FarmerOwnedQuerysetMixin`, which filters every query by the signed-in farmer's profile. A farmer can never load another farmer's farms, stock or money records, even by typing an ID into the URL.

**Django Admin is for the ADMIN role only.** Django's `is_staff` and `is_superuser` are not extra columns. They are worked out from the role (`role == ADMIN`), so the role stays the single source of truth and no new role or permission system is introduced. Django's Groups screen is hidden for the same reason. A farmer who tries to sign in to the admin site is refused ([screenshot 06](evidence/screenshots/06_farmer_refused_by_admin.png)).

All of this is covered by tests: anonymous → login redirect; buyer on a farmer page → 403; deactivated user → 403; farmer → admin refused; admin → admin allowed.

## 4. Database configuration

Settings read the connection from environment variables (no passwords in git):

```
DB_NAME=sams  DB_USER=sams  DB_PASSWORD=...  DB_HOST=localhost  DB_PORT=5432
```

`AUTH_USER_MODEL = "accounts.User"`, `TIME_ZONE = "Africa/Douala"` (WAT), `ATOMIC_REQUESTS = True` (each request runs in one transaction, matching the design's transaction rules).

### Set-up on a new machine (Windows)

1. Install **PostgreSQL 15 or later** (EDB installer from postgresql.org; keep the default port 5432).
2. In pgAdmin or `psql` as the `postgres` user:
   ```sql
   CREATE ROLE sams LOGIN PASSWORD 'choose-a-password' CREATEDB;   -- CREATEDB lets tests create test_sams
   CREATE DATABASE sams OWNER sams ENCODING 'UTF8';
   ```
3. In the project folder:
   ```bash
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   copy .env.example .env          # then edit DB_PASSWORD and DJANGO_SECRET_KEY
   python manage.py migrate
   python manage.py createsuperuser             # creates an ADMIN
   python manage.py seed_demo_accounts --password "SomeLocalPassword1"   # optional demo data
   python manage.py test accounts
   python manage.py runserver                   # http://127.0.0.1:8000/admin/
   ```

## 5. Evidence

| File | Shows |
|---|---|
| [`evidence/01_check_and_migrations.txt`](evidence/01_check_and_migrations.txt) | `manage.py check` clean; all migrations applied |
| [`evidence/02_accounts_0001_generated_sql.sql`](evidence/02_accounts_0001_generated_sql.sql) | the SQL Django runs on PostgreSQL for the accounts tables |
| [`evidence/03_postgresql_tables_and_data.txt`](evidence/03_postgresql_tables_and_data.txt) | PostgreSQL version, the live `users`, `farmer_profiles`, `buyer_profiles` tables with keys and CHECK constraints, demo rows |
| [`evidence/04_test_run.txt`](evidence/04_test_run.txt) | 20 tests passing against PostgreSQL |
| [`evidence/screenshots/`](evidence/screenshots/) | 00 e-mail login · 01 admin home with the three models · 02 users with roles · 03 farmer user with profile · 04 farmer profiles · 05 buyer profiles · 06 farmer refused by admin · 07 role choices when adding a user |

## 6. Dependencies

| Dependency | Version | Why |
|---|---|---|
| Python | 3.11 (3.10–3.13 supported by Django 5.2) | runtime |
| Django | 5.2.19 (LTS, supported to April 2028) | framework; `CheckConstraint(condition=…)` and `db_default` need ≥ 5.0/5.1 |
| psycopg[binary] | 3.3.9 | PostgreSQL driver (binary wheel, no compiler needed on Windows) |
| python-dotenv | 1.2.4 | loads `.env` |
| PostgreSQL | 15+ (tested on 16.2) | Django 5.2 needs 14+; the approved design needs 15+ for `UNIQUE NULLS NOT DISTINCT` in later tables |

## 7. Issues encountered and how they were handled

1. **The repository had no Django project yet** (only the README). A minimal project (`config/`) was created so the accounts app could run. These are shared files: see section 8 for what Lum needs to confirm.
2. **No PostgreSQL on the development PC, and system installs were not possible.** A portable PostgreSQL 16.2 server (the `pgserver` Python package) was used for the evidence. This does not change the project: it connects to any PostgreSQL through `.env`.
3. **`invalid value for parameter "TimeZone": "UTC"` on first `migrate`.** The portable PostgreSQL build shipped without its time-zone database, and Django sets the session time zone on every connection. Fixed locally by supplying the standard IANA time-zone files. Normal PostgreSQL installers include them; if a teammate sees this error, their PostgreSQL install is incomplete.
4. **The custom user model must exist before the first `migrate`.** Anyone who ran `migrate` on a project without `AUTH_USER_MODEL = "accounts.User"` must drop and recreate their local database before using this branch.
5. **Foreign-key delete behaviour.** The approved SQL uses `ON DELETE RESTRICT`. Django creates foreign keys as `DEFERRABLE INITIALLY DEFERRED` without an `ON DELETE` clause and enforces `PROTECT` itself. The result is the same: deleting a user who has a profile is refused (tested), and PostgreSQL still blocks it at commit if attempted outside Django.
6. **Extra framework tables.** Django adds `auth_group`, `auth_permission`, `django_session`, `django_admin_log`, `django_content_type` and `django_migrations`. They are Django internals, not part of the SAMS data model, as noted in the design.
7. **Database-level defaults.** Django normally applies defaults only in Python; `db_default` was used so `is_active` (TRUE) and `buyer_type` ('INDIVIDUAL') also default inside PostgreSQL, as the design specifies.

## 8. To confirm with Lum (shared configuration)

- Project package name `config/` and the layout (one app per module, added later: `production`, `inventory`, `marketplace`, `finance`).
- `ATOMIC_REQUESTS = True`, `TIME_ZONE = "Africa/Douala"`, Django **5.2 LTS** pin in `requirements.txt`.
- `LOGIN_URL` points to the admin login for now; it will change to the SAMS sign-in page when registration and sign-in views (UC-01, UC-02) are built.
- `.gitignore` and `.env.example` contents.

## 9. Next steps

- Sign-in, sign-out and registration pages (UC-01, UC-02) using `register_farmer` / `register_buyer`.
- Role-based landing pages: farmer dashboard, buyer marketplace, admin panel.
- Module apps start from these models: `farms.farmer` → `FarmerProfile`, `orders.buyer` → `BuyerProfile`.
