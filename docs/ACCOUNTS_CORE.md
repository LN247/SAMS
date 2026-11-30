# SAMS Accounts Core: implementation notes

**Owner:** Njoya Medin Praise (Technical Lead, Database and Core Authentication)
**Branch:** `feature/accounts-core-v2` (built on `main` after review of PR #1)
**App:** `apps/accounts` (`apps.accounts.apps.AccountsConfig`, app label `accounts`)
**Stack:** Django 5.2 LTS · SQLite (default) or PostgreSQL (optional, `DB_ENGINE=postgresql`)

## Deliverables at a glance

| Deliverable (task sheet) | Status | Where |
|---|---|---|
| Custom User model | Done | [`apps/accounts/models.py`](../apps/accounts/models.py), `User` |
| Roles FARMER, BUYER, ADMIN | Done, enforced by Django **and** by a database CHECK constraint; fixed after creation | `Role` in `models.py` |
| FarmerProfile and BuyerProfile | Done, always created with the user | `models.py`, [`services.py`](../apps/accounts/services.py), admin |
| PostgreSQL configuration | Uses the existing `DB_ENGINE` switch in `config/settings.py`; SQLite stays the default | [`.env.example`](../.env.example) |
| Models in Django Admin | Done | [`admin.py`](../apps/accounts/admin.py) · [screenshots](evidence/screenshots/) |
| Database configuration evidence | Done | [`docs/evidence/`](evidence/) |
| How roles control access | Section 3 + code | [`permissions.py`](../apps/accounts/permissions.py) |
| Dependencies and issues | Sections 6–7 | this file |
| Tests | **40 tests pass on SQLite and on PostgreSQL** | [`tests.py`](../apps/accounts/tests.py), [`evidence/04_test_run_sqlite.txt`](evidence/04_test_run_sqlite.txt), [`evidence/05_test_run_postgresql.txt`](evidence/05_test_run_postgresql.txt) |

## Review of PR #1: how each point was addressed

| # | Review comment | Change |
|---|---|---|
| 1 | Move accounts under `apps/`; no duplicate root app | All code is in `apps/accounts/`; the root `accounts/` app is gone. |
| 2 | Keep all five apps in `INSTALLED_APPS` | `INSTALLED_APPS` from `main` is unchanged. |
| 3 | Keep the SQLite fallback; PostgreSQL optional | The `DB_ENGINE` switch from `main` is unchanged. Tests pass on both engines. |
| 4 | Reconcile `config/settings.py` with `main` | `main`'s settings are kept as they are (environment loading, apps, middleware, `TIME_ZONE = 'UTC'`). Only an *Authentication* block was added at the end: `AUTH_USER_MODEL`, `LOGIN_URL`, `LOGIN_REDIRECT_URL`, `LOGOUT_REDIRECT_URL`. `config/urls.py` gains one line: `path('accounts/', include('apps.accounts.urls'))`. |
| 5 | Merge `requirements.txt` | Left unchanged: it already contains everything needed (Django 5.2.19, psycopg 3.3.9 + binary, python-dotenv). No new packages. |
| 6 | Restore and extend `README.md` | Every section of the `main` README is kept word for word, and section 13 *Accounts and Authentication* was added. The leftover merge-conflict markers in `main`'s README (`<<<<<<< HEAD` … `>>>>>>> origin/main`, wrapping the old two-line stub) were removed. |
| 7 | Update paths and imports to `apps.accounts` | AppConfig from `main`; migration regenerated (it imports `apps.accounts.managers`); management command and docs updated. |
| 8 | `AUTH_USER_MODEL` references to `apps.accounts.User` | The model lives in `apps.accounts.models.User`. The **setting value** must be `'accounts.User'`, because Django only accepts `'<app_label>.<ModelName>'` and the label of `apps.accounts` is `accounts`. `'apps.accounts.User'` fails at start-up with `ValueError: Invalid model reference 'apps.accounts.User'. String model references must be of the form 'app_label.ModelName'` (checked; see [`evidence/06_auth_user_model_check.txt`](evidence/06_auth_user_model_check.txt)). Code imports the model as `from apps.accounts.models import User` or uses `get_user_model()`. |
| 9 | No wrong or missing profile when a role changes | (a) The **role is fixed after creation**: `User.save()`/`clean()` refuse a role change, and the admin shows the role read-only. (b) On **Add user** the admin shows both profile sections and requires the one that matches the role: a FARMER without a farmer profile, or a BUYER with a farmer profile, is refused and nothing is saved. ADMIN accounts have no profile. (c) `FarmerOwnedQuerysetMixin` refuses a FARMER whose profile is missing. |
| 10 | Tests for `FarmerOwnedQuerysetMixin` and the class-based mixins | Added: anonymous → login, right/wrong role, several allowed roles, deactivated user, ownership filtering (sees only own records), non-farmer refused, farmer without profile refused. |
| 11 | A SAMS login route instead of `/admin/login/` | `/accounts/login/`, `/accounts/logout/` (POST) and `/accounts/home/`, with `LOGIN_URL = 'accounts:login'`. |

---

## 1. What was built

```
apps/accounts/
  models.py           User, FarmerProfile, BuyerProfile, Role, BuyerType
  managers.py         UserManager: e-mail login, role always required
  services.py         register_farmer / register_buyer (user + profile in one transaction)
  permissions.py      role_required, RoleRequiredMixin, FarmerRequiredMixin, BuyerRequiredMixin, FarmerOwnedQuerysetMixin
  admin.py            users and both profiles; role-aware profile sections; no delete; Groups hidden
  forms.py, views.py, urls.py, templates/accounts/   sign-in, sign-out, home
  templates/admin/accounts/user/add_form.html          admin "Add user" instructions
  migrations/0001_initial.py
  management/commands/seed_demo_accounts.py
  tests.py            40 tests
```

## 2. How the code follows the approved database design

Table and column names match the Member 3 data dictionary (`db_table`, `db_column`), so the code, the ERD and the data dictionary agree.

| Approved design (`users`) | Django field | Notes |
|---|---|---|
| `user_id` BIGINT PK | `BigAutoField(primary_key=True)` | |
| `email` VARCHAR(254) UNIQUE | `EmailField(unique=True)` | login name; lower-cased on save and at sign-in |
| `password_hash` VARCHAR(128) | `password` (`db_column="password_hash"`) | salted PBKDF2 hash; plain passwords never stored |
| `first_name`, `last_name` VARCHAR(100) | `CharField(100)` | |
| `phone_number` VARCHAR(20) UNIQUE NULL | `CharField(20, unique, null)` | blank stored as NULL so many users can have no phone |
| `role` CHECK IN (FARMER, BUYER, ADMIN) | `CharField(choices=Role)` + `CheckConstraint chk_users_role` | fixed after creation |
| `is_active` DEFAULT TRUE | `BooleanField(default=True, db_default=True)` | deactivate, never delete |
| `date_joined`, `last_login` | `DateTimeField` | `last_login` inherited from Django |

`farmer_profiles` and `buyer_profiles` follow the design the same way, including `chk_buyer_business_name` (a business buyer must have a business name). Business rules covered: **BR-01** (one role, matching profile), **BR-04** (ownership filtering helper), **BR-20** (no deletion: `on_delete=PROTECT`, no Delete in the admin).

## 3. How the account roles control system access

Every signed-in person has exactly **one role**, stored in `users.role`. The database refuses any value other than FARMER, BUYER or ADMIN, and the role cannot be changed later. Access is checked at two levels (approved design, Member 3 section 1.4):

1. **Role: may this kind of user use the feature at all?**
   Views use `@farmer_required`, `@buyer_required`, `@admin_required`, `@role_required(...)`, or the class mixins `FarmerRequiredMixin`, `BuyerRequiredMixin` and `RoleRequiredMixin(allowed_roles=...)`.
   - Not signed in → sent to the SAMS sign-in page (`/accounts/login/?next=…`).
   - Wrong role, or account deactivated → **403 Forbidden**.
   - Examples: only a BUYER can place an order; only a FARMER can open farm, stock, sales and finance pages; a public visitor can only browse listings and register.
2. **Ownership: which records may this user see?**
   Farmer pages use `FarmerOwnedQuerysetMixin` (`owner_lookup = "farmer_id"`, or for example `"farm__farmer_id"`), which filters every query by the signed-in farmer. A farmer cannot load another farmer's records, even by typing an ID in the URL.

**Django Admin is for the ADMIN role only.** `is_staff` and `is_superuser` are derived from `role == ADMIN` rather than stored as separate columns, so the role stays the single source of truth and no new role or permission system is introduced. Django's Groups screen is hidden for the same reason.

## 4. Database configuration

`config/settings.py` (from `main`) selects the database with `DB_ENGINE`:

| `DB_ENGINE` | Database | Use |
|---|---|---|
| `sqlite` (default) | `db.sqlite3` in the project folder | quick local development |
| `postgresql` | values of `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | the target database of the approved design |

For PostgreSQL (15 or later), create the role and database, then set `DB_ENGINE=postgresql` in `.env`:

```sql
CREATE ROLE sams LOGIN PASSWORD 'choose-a-password' CREATEDB;   -- CREATEDB lets tests create test_sams
CREATE DATABASE sams OWNER sams ENCODING 'UTF8';
```

Then: `python manage.py migrate`, `python manage.py createsuperuser`, `python manage.py test apps.accounts`.

## 5. Evidence

| File | Shows |
|---|---|
| [`01_check_and_migrations.txt`](evidence/01_check_and_migrations.txt) | `manage.py check` clean; all migrations applied (PostgreSQL) |
| [`02_accounts_0001_generated_sql.sql`](evidence/02_accounts_0001_generated_sql.sql) | SQL Django runs on PostgreSQL for the accounts tables |
| [`03_postgresql_tables_and_data.txt`](evidence/03_postgresql_tables_and_data.txt) | live `users`, `farmer_profiles`, `buyer_profiles` tables with keys and CHECK constraints, demo rows |
| [`04_test_run_sqlite.txt`](evidence/04_test_run_sqlite.txt) · [`05_test_run_postgresql.txt`](evidence/05_test_run_postgresql.txt) | 40 tests passing on each engine |
| [`06_auth_user_model_check.txt`](evidence/06_auth_user_model_check.txt) | why the setting is `'accounts.User'` (review point 8) |
| [`screenshots/`](evidence/screenshots/) | SAMS sign-in, home by role, admin home, users with roles, farmer with profile, profile lists, farmer refused by admin, add-user with profile rule |

## 6. Dependencies

No new packages: everything needed is already in `requirements.txt` on `main` (Django 5.2.19, psycopg 3.3.9 + psycopg-binary, python-dotenv 1.2.4). PostgreSQL 15+ is needed only when `DB_ENGINE=postgresql` (Django 5.2 supports 14+; the approved design uses 15+ features in later tables).

## 7. Issues encountered

1. **`AUTH_USER_MODEL` format** (review point 8): it must be `'accounts.User'`; see the table above.
2. **The custom user model must exist before the first `migrate`.** Anyone who already ran `migrate` on `main` (which used Django's default user) must delete `db.sqlite3`, or drop their PostgreSQL database, and run `migrate` again.
3. **PostgreSQL without time-zone data:** the portable PostgreSQL used for testing on one PC shipped without its time-zone files, giving `invalid value for parameter "TimeZone": "UTC"`. Normal installers include them; the error means the PostgreSQL install is incomplete.
4. **Foreign keys:** the approved SQL uses `ON DELETE RESTRICT`. Django creates foreign keys `DEFERRABLE INITIALLY DEFERRED` and enforces `PROTECT` itself, with the same effect (tested).
5. **Framework tables:** Django adds `auth_group`, `auth_permission`, `django_session`, `django_admin_log`, `django_content_type` and `django_migrations` (Django internals, not part of the SAMS data model).
6. **`requirements.txt` on `main` is saved as UTF-16** (probably from `pip freeze >` in PowerShell). pip reads it, but some tools and GitHub's dependency graph expect UTF-8; re-saving it as UTF-8 is suggested. It was not changed in this branch.

## 8. Next steps

- Registration pages (UC-01) using `register_farmer` / `register_buyer`.
- Role-specific landing pages once the module apps have views.
- Module models link to these: `farms.farmer` → `FarmerProfile`, `orders.buyer` → `BuyerProfile`.
