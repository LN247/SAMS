# SAMS
A smart algricultural management system that helps commercial farmers monitor their farms from cultivation to the market

## Getting started (development)

Requirements: Python 3.11+, PostgreSQL 15+.

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows  (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env            # then set DB_PASSWORD and DJANGO_SECRET_KEY
python manage.py migrate
python manage.py createsuperuser  # creates an ADMIN account
python manage.py runserver        # http://127.0.0.1:8000/admin/
```

Create the database first (as the `postgres` user):

```sql
CREATE ROLE sams LOGIN PASSWORD 'choose-a-password' CREATEDB;
CREATE DATABASE sams OWNER sams ENCODING 'UTF8';
```

Run the tests: `python manage.py test`

## Project layout

| Path | Purpose |
|---|---|
| `config/` | Django project settings and URLs |
| `accounts/` | Core: custom user (FARMER / BUYER / ADMIN), farmer and buyer profiles, role-based access |
| `docs/ACCOUNTS_CORE.md` | Accounts implementation notes, database configuration, evidence |
