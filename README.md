# DiGiLab

A Flask-based management system for library owners to handle seat allocation, student registrations, and subscription renewals, with a separate administrative layer for overseeing multiple library owners and an automated engine for tracking and surfacing upcoming subscription expiries.

## Problem Statement

Library/study-space owners running a paid-seat model need to track which students hold which seats, when each student's subscription is due to expire, and act before it lapses — without maintaining spreadsheets or missing renewals by hand. DiGiLab centralizes this into two role-scoped dashboards (admin and owner) backed by a database and a background scheduler, so expiry tracking happens automatically rather than depending on someone remembering to check.

## Overview

The application is built on Flask with two distinct user roles:

- **Admins** oversee library owners on the platform — managing owner accounts and visibility across libraries.
- **Library Owners** manage their own library's day-to-day operations — seats, student registrations, and subscription status.

A background scheduler (`check_expiry_scheduler.py`, backed by `automations/reminder_engine.py`) periodically checks subscription end dates and generates reminders for renewals approaching expiry, removing the need for manual tracking.

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python, Flask |
| Frontend | HTML, CSS, JavaScript (server-rendered templates) |
| Database | PostgreSQL |
| Scheduling / Automation | Python-based scheduler (`check_expiry_scheduler.py`) |
| Config | Environment variables via `.env` |
| Version Control | Git & GitHub |

## Project Structure

```
DiGiLab/
├── app.py                          # Application entry point
├── config.py                       # App configuration
├── check_expiry_scheduler.py       # Scheduled job: checks subscription expiries
├── .env                            # Environment variables (not committed)
├── .gitignore
│
├── automations/
│   └── reminder_engine.py          # Generates expiry reminders
│
├── database/
│   └── schema.sql                  # Database schema
│
├── templates/
│   ├── login.html
│   ├── register.html
│   ├── admin_dashboard.html
│   ├── owner_dashboard.html
│   └── owner_details.html
│
└── static/                         # CSS, JS, static assets
```

## Features

- Authenticated login and registration
- Role-separated dashboards for admins and library owners
- Owner account management (admin side)
- Per-seat, per-student subscription and expiry tracking
- Automated background job that flags subscriptions nearing expiry
- Responsive front-end templates

## Known Issues / Not Yet Done

Documenting these honestly rather than presenting the project as more finished than it is:

- **Database naming inconsistency in the docs.** The tech stack lists PostgreSQL, but the setup instructions currently say to import `schema.sql` into MySQL. These are different database engines with incompatible syntax in places — this needs to be resolved to one database (the one the code/driver actually targets) before the setup steps can be trusted as written.
- **Reminders are generated but not yet delivered anywhere.** The scheduler identifies expiring subscriptions, but there is no email or SMS delivery mechanism yet — reminders currently need to be viewed from within the dashboard rather than being pushed to the owner.
- **No payment gateway integration** — subscription renewal is tracked, not processed; owners still need to collect payment outside the system.
- **No role-based permission granularity beyond admin/owner** — there's no support yet for, e.g., staff accounts under an owner with restricted access.
- **`.env` is listed in the repo structure** — confirm it's covered by `.gitignore` and was never committed with real credentials; rotate any secrets that may have been exposed if it was.

## Installation

### Prerequisites
Python 3.x and a running PostgreSQL instance.

1. **Clone the repository**
   ```
   git clone https://github.com/NilamThakare/DiGiLab.git
   cd DiGiLab
   ```

2. **Create and activate a virtual environment**

   Windows:
   ```
   python -m venv .venv
   .venv\Scripts\activate
   ```

   Linux / macOS:
   ```
   python -m venv .venv
   source .venv/bin/activate
   ```

3. **Install dependencies**
   ```
   pip install -r requirements.txt
   ```

4. **Configure environment variables**

   Create a `.env` file in the project root:
   ```
   DB_HOST=localhost
   DB_USER=your_username
   DB_PASSWORD=your_password
   DB_NAME=your_database
   SECRET_KEY=your_secret_key
   ```

5. **Set up the database**

   Import `database/schema.sql` into your PostgreSQL instance:
   ```
   psql -U your_username -d your_database -f database/schema.sql
   ```

6. **Run the application**
   ```
   python app.py
   ```

7. **Run the expiry scheduler** (separately, if not invoked from `app.py`)
   ```
   python check_expiry_scheduler.py
   ```

## Future Improvements

- Email and SMS delivery for expiry reminders (currently generated but not pushed to users)
- Payment gateway integration for renewal processing
- QR-code-based seat/attendance check-in
- An analytics dashboard for occupancy and renewal trends
- Finer-grained role-based permissions (e.g. staff roles under an owner)
- Dark mode

## Author

**Nilam Thakare**
GitHub: https://github.com/NilamThakare
LinkedIn: https://linkedin.com/in/nilam-t

## License

Open for personal and educational use.