# Barangay Buaya Information System

A full-stack web application designed to modernize local barangay governance and citizen services using **Django**, **PostgreSQL**, and **Tailwind CSS**.

---

## The Problem

Many barangay offices still rely on paper logbooks, manual certificate typing, spreadsheets, and walk-in follow-ups. This creates everyday bottlenecks for both residents and staff:

- **Slow document processing:** Residents queue in person just to request Barangay Clearances, Certificates of Residency, Certificates of Indigency, or Business Permits — with no way to check if their request is ready.
- **Scattered records:** Resident profiles, household groupings, barangay officials, and blotter records are hard to cross-check during clearance screening or indigency verification.
- **Lack of incident visibility:** Citizens have no structured channel to report community hazards, disturbances, or disputes with photo evidence and track whether the barangay has taken action.
- **Manual reporting & accountability gaps:** Demographic summaries, fee collections, and staff actions are tedious to compile accurately without centralized auditing.

**Barangay Buaya Information System** addresses these challenges by unifying resident self-service, incident reporting, and role-based barangay administration in one secure platform.

---

## Key Features

### Public Citizen Portal
- **Online Certificate Requests & Live Tracking:** Citizens request documents online, receive a unique tracking code (`BB-YYYY-XXXXXX`), and monitor approval/claim progress without needing an account.
- **QR Code Authenticity Verification:** Printed certificates include a scannable QR code linked to a public verification endpoint.
- **Citizen Incident Reporting & Progress Tracker:** Residents (or guests) can submit incident reports with optional photo evidence, receive a tracking code (`INC-YYYY-XXXXXX`), and view verification status and official barangay action remarks online.
- **Optional Resident Portal Account:** Residents can optionally register to auto-fill future requests and view their personal history of document requests and incident reports.
- **Community Hub:** Public Officials Directory, Announcements with comments/likes, Event Calendar, Barangay Profile, and 1–5 Star Citizen Feedback.

### Staff & Governance Portal (Role-Based Access Control)
- **Resident & Household Registry:** Multi-filter resident search, Zone/Purok management, Household grouping (with income bracket tagging for faster Certificate of Indigency verification), archive/restore support, CSV export, and printable CR80 Barangay Resident ID cards.
- **Document Services Workflow:** Pending review queue with inline **Blotter Clearance Screening** and **Indigency Household** indicators, dynamic signatory resolution, Official Receipt (`OR #`) logging, and printable certificates.
- **Incident Triage & Katarungang Pambarangay (Blotter):** Review citizen incident reports, inspect photo evidence, post public-facing action remarks, manage configurable categories/severities, or escalate verified reports into official Blotter cases with one click.
- **Officials & Council Management:** Configurable positions with seat limits, voter-verified official appointments, and end-term historical archives.
- **Analytics, Fee Collections & Audit Trail:** Database-backed Chart.js demographic reports, Official Receipt fee collection reports (with CSV export), live sidebar notification badges, and centralized activity/session auditing.

---

## Tech Stack

- **Backend:** Python, Django, Django ORM + parameterized PostgreSQL queries
- **Database:** PostgreSQL (`psycopg[binary]`)
- **Frontend:** Tailwind CSS v4, Django Template Language (DTL), HTMX, Alpine.js, Chart.js, FullCalendar v6
- **Utilities:** Pillow (image verification), `qrcode`, `django-environ`, WhiteNoise, Gunicorn

---

## Project Structure

```text
.
├── config/                    # Settings (base, development, production, test) & root URLs
├── apps/
│   ├── core/                  # Barangay profile, RBAC mixins, secure upload helpers, seed_demo
│   ├── accounts/              # Custom User, flexible Role/Permission RBAC, sessions, Resident & Super Admin portals
│   ├── audit/                 # Centralized activity log & auditing service
│   ├── residents/             # Zones/Puroks, Resident registry, Households, CSV export & printable ID cards
│   ├── officials/             # Positions with seat limits, active/end-term officials, active signatories
│   ├── documents/             # Certificate types, requests, tracking codes, QR verification & printing
│   ├── blotter/               # Citizen incident reporting, live tracker, official Blotter cases & clearance screening
│   ├── announcements/         # Community posts, comments, and likes
│   ├── events/                # Calendar event management & public schedule feed
│   ├── feedback/              # Resident feedback & admin inbox
│   └── reports/               # Demographic analytics, fee collections & CSV exports
├── templates/                 # Public, admin, and print-ready templates
└── static/                    # Tailwind CSS source/compiled assets & seals
```

---

## Local Setup & Operation

### Prerequisites
- Python 3.12+
- PostgreSQL 16+ (or SQLite for quick local evaluation)
- Node.js 20+ & npm (for compiling Tailwind CSS)

### 1. Clone & Create a Virtual Environment
```bash
git clone https://github.com/mikeee-21/Buaya_InfoSystem.git
cd Buaya_InfoSystem

python -m venv .venv
# Windows (PowerShell):
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
source .venv/bin/activate

pip install -r requirements.txt
```

### 2. Configure Environment Variables
Copy `.env.example` to `.env` and fill in your own local values (never commit `.env`):
```bash
cp .env.example .env
```
Create an empty PostgreSQL database matching `DB_NAME` in your `.env`, or set `USE_SQLITE=True` in `.env` for a zero-config local SQLite database.

### 3. Build Frontend Styles & Apply Migrations
```bash
npm install
npm run css:build
python manage.py migrate
```

### 4. Create an Administrator Account (Recommended for Normal / Production Use)
```bash
python manage.py createsuperuser
```

### 5. Optional: Populate Local Sample Data (`seed_demo`)
For **local development and testing only**, you can populate realistic sample zones, residents, households, officials, certificate types, incident categories, and demo accounts using the idempotent management command:

```bash
python manage.py seed_demo
```

> **Security Note:** `seed_demo` is strictly for local evaluation and prints sample development login details directly in your terminal. Do **not** run `seed_demo` in a public or production deployment — use `createsuperuser` with strong, unique credentials instead.

### 6. Start the Development Server
```bash
python manage.py runserver
```
Open `http://127.0.0.1:8000/` in your browser.

---

## Running the Automated Test Suite

Tests run against an isolated in-memory database (no local PostgreSQL changes):

```bash
python manage.py test apps --settings=config.settings.test -v 2
```
