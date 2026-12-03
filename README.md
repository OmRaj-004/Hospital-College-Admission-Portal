# Hospital College Admission Portal (Python + Flask + PostgreSQL)

A full-stack **College Admission Portal** built with **Python, Flask, Jinja2, Tailwind CSS, and PostgreSQL**. It automates the admission lifecycle from registration and multi-step application submission to document verification, merit-list generation, and seat allocation.

## Features

- **Authentication**: Registration, login, session-based authentication with `bcrypt` password hashing, and role-based access (`applicant`, `admin`, `verification_staff`).
- **Multi-step Application Form**: Personal details → Academic details → Course selection → Review & submit, with draft saving.
- **Document Upload & Verification**: File type/size validation (`PDF`, `PNG`, `JPG`, `JPEG` up to 5 MB), staff approve/reject/re-upload workflow, and ownership-checked downloads.
- **Merit-List Generation**: Transactional score calculation, tie-breaking by submission timestamp, seat allocation (`selected` / `waiting`), and provisional/final publishing.
- **Admin Dashboard**: Application statistics, course CRUD management, application status updates, document verification queue, and audit logs.
- **PostgreSQL Database**: Relational schema with `users`, `applicants`, `courses`, `applications`, `documents`, `merit_lists`, `merit_entries`, `notifications`, and `audit_logs`.

## Project Structure

```
Hospital College Admission Portal/
├── app.py                  # Flask application entry point
├── config.py               # Environment configuration
├── db.py                   # PostgreSQL connection pool & query helpers
├── utils.py                # Auth decorators & helper functions
├── requirements.txt        # Python dependencies
├── .env                    # Environment variables
├── .env.example            # Example environment file
├── database/
│   └── schema.sql          # PostgreSQL schema + seed data
├── routes/
│   ├── auth.py             # Login, register, logout
│   ├── applicant.py        # Dashboard, multi-step apply, my applications
│   ├── documents.py        # Upload, download, verify documents
│   └── admin.py            # Applications, courses, verification, merit, audit
├── templates/              # Jinja2 + Tailwind CSS templates
└── uploads/                # Uploaded documents (created at runtime)
```

## Setup Instructions

### 1. Create and Initialize the PostgreSQL Database

```bash
psql -U postgres -c "CREATE DATABASE admission_portal;"
psql -U postgres -d admission_portal -f database/schema.sql
```

Default seeded admin user:
- **Email**: `admin@admissionportal.edu`
- **Password**: `admin123`

### 2. Configure Environment Variables

Edit `.env` with your PostgreSQL credentials:

```env
FLASK_ENV=development
PORT=5000
SECRET_KEY=change_this_to_a_random_secret
DB_HOST=localhost
DB_PORT=5432
DB_NAME=admission_portal
DB_USER=postgres
DB_PASSWORD=your_postgres_password
```

### 3. Install Dependencies & Run

```bash
python -m venv .venv
.venv\Scripts\activate        # On Windows
pip install -r requirements.txt
python app.py
```

Open `http://localhost:5000` in your browser.
