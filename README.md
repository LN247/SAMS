# Smart Agricultural Management System (SAMS)

## 1. Project Overview

The Smart Agricultural Management System (SAMS) is a web-based application designed to help individual farmers manage their agricultural activities from a centralized platform.

The system aims to simplify farm operations by providing tools for managing farm production, inventory and resources, market activities, sales, and financial records.

A farmer can manage multiple farms under one account.

## 2. Problem Statement

Many individual farmers manage their agricultural activities using manual records and disconnected methods. This can make it difficult to monitor production, track available resources, manage sales, and maintain accurate financial records.

SAMS seeks to address these challenges by providing an integrated digital platform for agricultural management.

## 3. Project Objectives

The main objectives are to:

- Provide a centralized platform for managing multiple farms.
- Support the recording and monitoring of agricultural production.
- Improve inventory and resource tracking.
- Facilitate produce listing, market visibility, and sales management.
- Support the recording and monitoring of farm-related financial transactions.

## 4. Core Functional Modules

### 4.1 Farm Production Management
Supports the management of farms, crops, planting activities, and production records.

### 4.2 Inventory and Resource Management
Supports the tracking of agricultural inputs, equipment, stock, and resource usage.

### 4.3 Market and Sales Management
Allows farmers to publish available produce for public browsing and manage customer orders.

### 4.4 Financial Management
Supports the recording of income, expenses, and other farm-related financial activities.

## 5. User Categories

- **Farmers:** Register, manage farms, record activities, manage inventory, publish produce, and track finances.
- **Buyers:** Browse published produce. Registration and sign-in are required before placing orders.
- **Public visitors:** Browse published produce without placing orders.

## 6. Technology Stack

| Component | Technology |
|---|---|
| Backend | Python, Django |
| Frontend | HTML, CSS, JavaScript, Bootstrap |
| Database | PostgreSQL |
| Local development database | SQLite |
| Version control | Git and GitHub |

## 7. System Architecture

SAMS follows a modular monolithic architecture. The application is organized into separate Django apps that share a central relational database.

The initial Django application structure consists of:

- `accounts`: User accounts and authentication.
- `production`: Farm and production management.
- `inventory`: Agricultural resources and stock management.
- `marketplace`: Produce listings and sales management.
- `finance`: Financial records and transactions.

## 8. Payment Approach

The system will support the recording of payment methods such as:

- Cash
- Bank transfer
- Mobile Money

Payments will be recorded manually. Automated payment gateway integration is outside the current project scope.

## 9. Project Scope and Limitations

The current project focuses on a web-based agricultural management platform for individual farmers.

The following are outside the current scope:

- AI-powered crop disease diagnosis.
- IoT and drone integration.
- Native Android or iOS applications.
- Automated payment processing.

## 10. Development Status

**Current stage:** Core accounts and initial Farm Production Management are implemented; the other functional modules remain in progress.

Completed:
- Django project initialized.
- Five functional Django apps created and registered.
- PostgreSQL-ready database configuration prepared.
- Local development environment configured.
- Role-based authentication and farmer/buyer profiles implemented.
- Public landing, login, and sign-up pages integrated with Django authentication.
- Farmer-scoped farm and plot registration, listing, details, and editing implemented.
- Initial project documentation and focused account/production tests added.

Pending:
- Inventory, marketplace, and finance functionality.
- Remaining features and integrations across the functional modules.
- Deployment configuration and release validation.

## 11. Local Setup

### Prerequisites
- Python 3.13 or compatible version.
- Git.

### Installation

1. Clone the repository.
2. Create and activate a virtual environment.
3. Install dependencies:

```powershell
pip install -r requirements.txt
```

4. Configure environment variables using `.env.example` as a reference.
5. Run Django checks:

```powershell
python manage.py check
```

6. Start the development server:

```powershell
python manage.py runserver
```

The application will be available at `http://127.0.0.1:8000/`.

## 12. Project Team

The project is developed collaboratively by a team of five members, with responsibilities distributed across project coordination, technical development, module implementation, testing, and documentation.

---

**Project:** Smart Agricultural Management System (SAMS)  
**Project Type:** Undergraduate Software Engineering Project  
**Architecture:** Modular Monolith  
**Platform:** Web Application

---

## 13. Accounts and Authentication

The `apps.accounts` app implements the core account entities of the approved database design.

- **Custom user model** (`AUTH_USER_MODEL = 'accounts.User'`, defined in `apps/accounts/models.py`): users sign in with their e-mail address and have exactly one role: `FARMER`, `BUYER` or `ADMIN`. The role is fixed when the account is created.
- **Farmer and buyer profiles** (`FarmerProfile`, `BuyerProfile`): created together with the user, so a farmer always has a farmer profile and a buyer always has a buyer profile.
- **Role-based access** (`apps/accounts/permissions.py`): views are limited by role, and farmer pages only show the signed-in farmer's own records.
- **Sign-in pages:** `/accounts/login/`, `/accounts/logout/`, `/accounts/home/`. The Django Admin (`/admin/`) is for `ADMIN` accounts only.

### Using PostgreSQL instead of SQLite

SQLite remains the default. To use PostgreSQL, create the database and set `DB_ENGINE=postgresql` with the connection values in `.env`:

```sql
CREATE ROLE sams LOGIN PASSWORD 'choose-a-password' CREATEDB;   -- CREATEDB lets the tests create a test database
CREATE DATABASE sams OWNER sams ENCODING 'UTF8';
```

### First run

```powershell
python manage.py migrate
python manage.py createsuperuser                                   # creates an ADMIN account
python manage.py seed_demo_accounts --password "SomeLocalPassword1" # optional demo farmers and buyers
python manage.py test apps.accounts
```

Details, design decisions and evidence: [`docs/ACCOUNTS_CORE.md`](docs/ACCOUNTS_CORE.md).
