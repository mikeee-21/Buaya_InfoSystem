# Barangay Buaya Information System (Django Modernization)

A full-stack modernization and architectural rebuild of my 2nd-year college Information Management project (**Barangay Buaya Information System**), migrated from framework-less procedural PHP into a secure, modular, production-ready **Django + PostgreSQL + Tailwind CSS** web application.

---

## Before vs. After: Developer Growth Highlight

| Dimension | 2nd-Year College PHP Version (`Buaya_InfoSystem/`) | 4th-Year Modernized Django Version (`buaya_django/`) |
|---|---|---|
| **Architecture** | 100+ procedural PHP endpoints, copy-pasted HTML navbars/sidebars across 40+ files | Clean Django **MVT + Service Layer** across 9 modular domain apps with reusable base templates |
| **Access Control & RBAC** | `permission_helper.php` written but never called; admin/superadmin pages and mutating endpoints accessible unauthenticated | Server-side `AdminRequiredMixin`, `SuperAdminRequiredMixin`, and granular `RolePermissionRequiredMixin` enforced on every protected view, plus permission-aware navigation |
| **Security** | Unrestricted file uploads, path-traversal file delete, missing CSRF tokens, password hashes in JSON responses, pervasive `innerHTML` XSS, hardcoded DB credentials | Django CSRF everywhere, auto-escaped templates + HTMX partials, Pillow-validated UUID uploads, `.env` secrets, session fixation protection, and login rate-limiting/lockout |
| **Document Workflow** | Hardcoded Punong Barangay name, no status tracking for residents, client-supplied `res_id`, broken claim modal | Server-side resident matching, unique **Tracking Code** lookup, email notifications, **QR Code verification**, and dynamic Punong Barangay & Secretary signatories |
| **Analytics & Reporting** | Hardcoded static `[30, 20, 50]` requests chart, inconsistent archived-resident filtering | 4 real database-backed Chart.js charts (Django ORM + parameterized PostgreSQL `AGE()` SQL), printable reports, and CSV exports |
| **Frontend UI** | Conflicting AdminLTE 3 + Bootstrap 4 + Bootstrap 5 + duplicate jQuery loads | Unified, responsive **Tailwind CSS v4 + Alpine.js + HTMX** design system |
| **Quality Assurance** | No automated tests; no reproducible setup | Automated Django test suite covering auth, RBAC, workflows, uploads, XSS escaping, and idempotent `seed_demo` |

---

## Tech Stack

- **Backend:** Python 3.14, Django 6, Django ORM + parameterized PostgreSQL SQL
- **Database:** PostgreSQL 18 (`psycopg[binary]`)
- **Frontend:** Tailwind CSS v4, Django Template Language (DTL), HTMX, Alpine.js, Chart.js, FullCalendar v6
- **Utilities:** Pillow (image validation), `qrcode` (certificate verification QR codes), `django-environ`, WhiteNoise, Gunicorn

---

## Project Structure

```text
buaya_django/
├── config/                    # Settings (base, development, production, test) & root URLs
├── apps/
│   ├── core/                  # BarangayProfile, RBAC mixins, safe image uploads, seed_demo command
│   ├── accounts/              # Custom User, flexible Role/Permission RBAC, LoginSession, Super Admin console
│   ├── audit/                 # Centralized AuditLog model & log_activity() service
│   ├── residents/             # Zones/Puroks, Resident Registry, 10-filter HTMX search, Archive/Restore, CSV
│   ├── officials/             # Dynamic-slot Positions, voter-only Officials, End-Term history, active signatories
│   ├── documents/             # CertificateTypes, Request workflow, Tracking Code, Email alerts, QR Print & Verify
│   ├── announcements/         # Multi-image Announcements, XSS-safe Comments, per-user/session Likes
│   ├── events/                # Timezone-safe FullCalendar v6 Event CRUD & public feed
│   ├── feedback/              # Validated 1-5 Star Resident Feedback & Admin Inbox
│   └── reports/               # Live KPIs, 4 DB-backed Analytics Charts, Printable Reports & CSV Export
├── templates/                 # Unified base_public.html, base_admin.html, base_print.html & app templates
└── static/                    # Tailwind CSS source/output & Barangay Buaya seals
```

---

## Quick Local Setup (Windows + PostgreSQL 18)

### 1. Create the PostgreSQL Database
Open **pgAdmin 4** (or `psql`) and create an empty database named:
```sql
CREATE DATABASE buaya_info_system;
```

### 2. Configure Environment Variables
Copy `.env.example` to `.env` and set your local PostgreSQL credentials (`DB_PASSWORD`):
```env
USE_SQLITE=False
DB_NAME=buaya_info_system
DB_USER=postgres
DB_PASSWORD=your_postgres_password
DB_HOST=localhost
DB_PORT=5432
```

### 3. Activate Virtual Environment, Migrate & Seed Demo Data
```powershell
cd "d:\Projects\Personal Projects\Barangay Buaya\buaya_django"
.\.venv\Scripts\Activate.ps1
python manage.py migrate
python manage.py seed_demo
```

### 4. Build Tailwind CSS & Start the Server
```powershell
npm run css:build
python manage.py runserver
```

Visit **`http://127.0.0.1:8000/`**!

---

## Demo Accounts (Created by `seed_demo`)

| Role | Username | Password | Access Scope |
|---|---|---|---|
| **Super Admin** | `superadmin` | `SuperAdmin123!` | Full Super Admin console + all Barangay modules |
| **Barangay Secretary** | `secretary` | `Secretary123!` | Residents, Zones, Officials, Documents, Announcements, Calendar, Feedback, Reports, Audit |
| **Barangay Clerk** | `clerk` | `Clerk123!` | Residents, Document Requests & Printing, Announcements, Calendar |
| **SK Chairperson** | `skchair` | `SkChair123!` | View Residents, Announcements, Calendar, Reports |

---

## Running the Automated Test Suite

```powershell
python manage.py test apps --settings=config.settings.test -v 2
```
