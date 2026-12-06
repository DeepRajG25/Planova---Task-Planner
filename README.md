<div align="center">
  <img src="frontend/static/img/planova-logo.svg" alt="Planova Logo" width="76" height="76" />
  <h1>Planova</h1>
  <h3>Plan Smarter. Prioritize Better. Get Things Done.</h3>
  <p>
    A full-stack productivity, priority-based task planning, scheduling, notification, and feedback analytics platform built with Flask, SQLAlchemy, Alembic, Vanilla JavaScript, and Chart.js — engineered for local development and serverless deployment on Vercel.
  </p>
</div>

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [About Planova](#2-about-planova)
3. [Key Features](#3-key-features)
4. [Technology Stack](#4-technology-stack)
5. [Project Architecture](#5-project-architecture)
6. [Complete Folder Structure](#6-complete-folder-structure)
7. [Frontend Architecture](#7-frontend-architecture)
8. [Backend Architecture](#8-backend-architecture)
9. [Database Architecture](#9-database-architecture)
10. [Database Schema and Relationships](#10-database-schema-and-relationships)
11. [Installation Requirements](#11-installation-requirements)
12. [Prerequisites](#12-prerequisites)
13. [Local Development Setup](#13-local-development-setup)
14. [Environment Variables](#14-environment-variables)
15. [Database Configuration](#15-database-configuration)
16. [Running the Frontend](#16-running-the-frontend)
17. [Running the Backend](#17-running-the-backend)
18. [API Documentation](#18-api-documentation)
19. [Authentication and Authorization](#19-authentication-and-authorization)
20. [Notification System](#20-notification-system)
21. [Feedback Module](#21-feedback-module)
22. [Admin Analytics](#22-admin-analytics)
23. [Testing Instructions](#23-testing-instructions)
24. [Production Build](#24-production-build)
25. [Vercel Deployment](#25-vercel-deployment)
26. [Backend Deployment Considerations](#26-backend-deployment-considerations)
27. [Troubleshooting](#27-troubleshooting)
28. [Security Considerations](#28-security-considerations)
29. [Contribution Guidelines](#29-contribution-guidelines)
30. [Future Improvements](#30-future-improvements)

---

## 1. Project Overview

**Planova** is a web-based task planning and personal productivity platform designed around a cohesive dark-themed UI, four-level task prioritization (`P1`–`P4`), calendar deadline synchronization, real-time header notifications, and a user feedback & admin analytics loop.

---

## 2. About Planova

Many to-do apps either oversimplify work into flat lists or overwhelm users with complex enterprise boards. Planova emphasizes **what matters most today** through deterministic urgency scoring (`compute_urgency_score`), surfaces approaching and overdue deadlines via both the Dashboard and the Notification Center, keeps tasks and calendar events synchronized without duplicate database records, and gathers structured user feedback to guide product iteration.

---

## 3. Key Features

- **Dashboard (`/` & `/summary`):** Personalized greeting, 6 live metric cards, **Today's Focus** (top 5 urgency-ranked active tasks), **Upcoming Deadlines** (next 5 scheduled deadlines with 48-hour warning), **Priority Overview** progress bars, and a 7-day **Weekly Productivity Overview** Chart.js bar chart.
- **Task Management (`/tasks` & `/api/tasks/`):** Full CRUD, 4 priority levels (`Critical`, `High`, `Medium`, `Low`), built-in + custom categories, date validation (`deadline >= start_date`), quick filter tabs (`All`, `Today`, `Upcoming`, `Overdue`, `High Priority`, `Completed`), date-range filtering, search, and multi-mode smart sorting.
- **Calendar & Scheduling (`/calendar` & `/api/calendar/`):** Month, Week, and Day views; standalone `CalendarEvent` CRUD with hex color validation; automatic live rendering of tasks with deadlines.
- **Header Notification Center (`/api/notifications/`):** Bell icon and unread count badge beside `Logout`, dropdown panel with title, description, timestamp, read/unread styling, individual mark-as-read, Mark All as Read, empty/loading/error states, and deduplicated event generation.
- **Feedback & Suggestions (`/feedback` & `/api/feedback/`):** Overall Experience rating (1–5 stars) plus **three** individual rating criteria (**Ease of Use**, **Features**, **Performance**), multi-select liked features and improvement areas with `Other` inputs, feature suggestion box, `Yes`/`Maybe`/`No` recommendation, anonymous submission mode, and duplicate-submission prevention.
- **Profile & Account Settings (`/profile` & `/api/profile/`):** Manage Full Name, Username, Email, and Date of Birth with tailored success/error popups and password-confirmed permanent account deletion.
- **Admin Feedback Analytics (`/admin/feedback` & `/api/admin/feedback/analytics`):** Role-protected (`@admin_required`) dashboard with 5 summary cards, 4 dynamic Chart.js visualizations (star distribution, trends over time, most appreciated features, most requested improvements), and paginated comments that strictly mask identity for anonymous entries.

---

## 4. Technology Stack

| Layer | Technology | Version / Notes |
| :--- | :--- | :--- |
| **Language** | Python | `3.10+` (verified on `3.14.6`) |
| **Web Framework** | Flask | `3.0.3` (Application Factory + Blueprints) |
| **WSGI / Security** | Werkzeug | `3.0.2` (`ProxyFix`, password hashing) |
| **ORM & Migrations** | Flask-SQLAlchemy / Flask-Migrate | `3.1.1` / `4.0.7` (SQLAlchemy + Alembic) |
| **Database Drivers** | SQLite (built-in) / `psycopg2-binary` | `2.9.13` (PostgreSQL for Vercel production) |
| **Config** | `python-dotenv` | `1.0.1` |
| **Frontend** | HTML5, Jinja2, CSS3, Vanilla JS | ES6+ `fetch()` API, custom dark theme |
| **Charts** | Chart.js | Loaded via jsDelivr CDN |
| **Hosting** | Vercel | `@vercel/python` + `@vercel/static` |
| **Testing** | Python `unittest` | 22 automated unit & integration tests |

---

## 5. Project Architecture

Planova uses a layered Flask architecture where Jinja2 renders dark-themed page shells, Vanilla JS modules communicate asynchronously via JSON REST endpoints, thin route Blueprints delegate business logic to a dedicated `services/` package, and SQLAlchemy + Alembic manage database persistence.

```mermaid
flowchart TD
    Browser["User Browser (Jinja2 + Dark CSS + Vanilla JS + Chart.js)"]
    Browser -->|"HTML Page Requests"| Routes
    Browser -->|"Async JSON Fetch (/api/*, /summary)"| Routes

    subgraph Serverless ["Vercel / Flask WSGI Application (backend:create_app)"]
        Entry["api/index.py (Vercel) / backend/app.py (Local)"] --> AppFactory["create_app() + ProxyFix + Error Handlers"]
        AppFactory --> Routes["Route Blueprints (auth, dashboard, tasks, calendar, notifications, feedback, admin)"]
        Routes --> Services["Service Layer (auth_service, task_service, calendar_service, notification_service, feedback_service)"]
        Services --> Validators["validators.py & errors.py"]
        Services --> Models["SQLAlchemy ORM Models (models.py)"]
    end

    Models -->|"SQLite (Local) / PostgreSQL (Production)"| DB[("Database")]
```

---

## 6. Complete Folder Structure

```text
Planova---Task-Planner-main/
├── .env.example                                              # Safe environment variable template
├── .gitignore                                                # Excludes .env, venv/, instance/, .vercel/, .ruff_cache/, cache
├── .vercelignore                                             # Excludes dev/test/local DB files from Vercel serverless bundles
├── README.md                                                 # Complete project documentation
├── requirements.txt                                          # Root requirements pointing to backend/requirements.txt
├── vercel.json                                               # Vercel v2 builds and static/serverless routing
├── api/
│   └── index.py                                              # Vercel Python serverless WSGI entrypoint
├── backend/
│   ├── __init__.py                                           # App factory, ProxyFix, CORS/security headers, CLI commands
│   ├── app.py                                                # Local dev entry point
│   ├── config.py                                             # Env config, postgres:// normalization, cookie security
│   ├── errors.py                                             # AppError & centralized JSON/HTML error handlers
│   ├── models.py                                             # ORM models & indexes
│   ├── requirements.txt                                      # Pinned Python dependencies
│   ├── validators.py                                         # Input sanitization, rating/email/hex/date validation
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── admin.py                                          # /admin/feedback, /api/admin/feedback/analytics
│   │   ├── auth.py                                           # /api/auth/*, @login_required, @admin_required
│   │   ├── calendar.py                                       # /calendar, /api/calendar/*
│   │   ├── dashboard.py                                      # /, /summary, /tasks
│   │   ├── feedback.py                                       # /feedback, /api/feedback/*
│   │   ├── notifications.py                                  # /api/notifications/*
│   │   └── tasks.py                                          # /api/tasks/*
│   └── services/
│       ├── __init__.py
│       ├── auth_service.py                                   # User registration & credential verification
│       ├── calendar_service.py                               # Event CRUD & task-deadline calendar merging
│       ├── feedback_service.py                               # Feedback validation, deduplication, SQL analytics
│       ├── notification_service.py                           # Event-driven notifications, deduplication, mark-read
│       └── task_service.py                                   # Task CRUD, urgency scoring, dashboard summary
├── frontend/
│   ├── static/
│   │   ├── css/style.css                                     # Responsive dark-themed stylesheet
│   │   ├── img/planova-logo.svg                              # Brand logo & favicon
│   │   └── js/
│   │       ├── admin_analytics.js                            # Summary cards, 4 Chart.js graphs, comment pagination
│   │       ├── calendar.js                                   # Month/Week/Day calendar & event/task modals
│   │       ├── dashboard.js                                  # Dashboard widgets, quick-edit modal, Chart.js bar chart
│   │       ├── feedback.js                                   # Star ratings, multi-selects, validation, idempotency
│   │       ├── notifications.js                              # Header bell, badge, dropdown, mark-read actions
│   │       └── tasks.js                                      # Task creation, filter tabs, sorting, edit modal
│   └── templates/
│       ├── admin_feedback.html                               # Admin Feedback Analytics dashboard
│       ├── base.html                                         # Shared header, notification dropdown, toast container
│       ├── calendar.html                                     # Calendar grid, upcoming sidebar, event/task modals
│       ├── dashboard.html                                    # Dashboard view and quick-edit modal
│       ├── error.html                                        # Centralized error page (400/401/403/404/405/413/500)
│       ├── feedback.html                                     # Feedback & Suggestions form
│       ├── login.html                                        # Sign-in and registration views
│       └── tasks.html                                        # Task management page and edit modal
├── instance/
│   └── planova.db                                            # Local SQLite database
├── migrations/
│   ├── alembic.ini                                           # Alembic configuration
│   ├── env.py                                                # Migration runner bound to Flask-Migrate
│   ├── README                                                # Alembic readme
│   ├── script.py.mako                                        # Migration file template
│   └── versions/
│       ├── 6358c0ea40ec_initial_schema.py                    # Core tables (users, tasks, goals, calendar_events, notifications, focus_sessions, notes)
│       ├── 2a80a2e5aa2b_add_user_full_name.py                # Adds users.full_name
│       ├── 402f0758e0c1_add_task_category_updated_at_completed_.py
│       └── 889f866728d2_add_notifications_feedback_admin_and_.py
└── tests/
    ├── __init__.py
    ├── test_admin_analytics.py                               # RBAC, empty state, averages, distributions, trends
    ├── test_core_app.py                                      # Core auth, tasks, dashboard, calendar regression tests
    ├── test_feedback.py                                      # Feedback validation, anonymity & duplicate-prevention tests
    ├── test_frontend_integrity.py                            # Element IDs, duplicate ID check, error & Vercel checks
    └── test_notifications.py                                 # Notification sync, read/unread, isolation tests
```

---

## 7. Frontend Architecture

The frontend uses Jinja2 server-rendered templates (`frontend/templates/`) paired with modular Vanilla ES6+ JavaScript files (`frontend/static/js/`) and a single shared stylesheet ([style.css](frontend/static/css/style.css)).
- **State & Rendering:** Each module maintains lightweight local state, fetches JSON via `fetch()`, escapes all user-supplied text with `document.createTextNode()` before DOM insertion, and uses `window.showToast()` for feedback.
- **Navigation:** `base.html` renders navigation links (`Dashboard`, `Tasks`, `Calendar`, `Feedback`, and `Admin Analytics` for admins), the Notification Bell + Unread Badge + Dropdown, and `Logout`.

---

## 8. Backend Architecture

The backend follows a clean Controller → Service → Model layering:
- **Controllers (`backend/routes/`):** Parse HTTP params/JSON, enforce `@login_required` or `@admin_required`, invoke service functions, and return structured JSON or rendered templates.
- **Services (`backend/services/`):** Encapsulate all business rules (urgency ranking, deadline alert generation, deduplication, feedback validation, SQL analytics aggregation).
- **Centralized Error Handling (`backend/errors.py`):** `AppError` exceptions and Flask HTTP error handlers automatically return JSON `{"error": "..."}` for `/api/*` and `/summary` requests and `error.html` for browser page requests.

---

## 9. Database Architecture

- **Local Development:** SQLite stored at `instance/planova.db`, managed via Alembic (`Flask-Migrate`).
- **Production (Vercel):** Managed PostgreSQL via `DATABASE_URL` (`postgres://` URLs are automatically normalized to `postgresql://` for SQLAlchemy 2.x).
- **Pooling & Performance:** `SQLALCHEMY_ENGINE_OPTIONS = {'pool_pre_ping': True}` prevents stale serverless connections; composite indexes speed up user task, calendar, notification, and feedback analytics queries.

---

## 10. Database Schema and Relationships

```mermaid
erDiagram
    users ||--o{ tasks : owns
    users ||--o{ calendar_events : owns
    users ||--o{ notifications : receives
    users ||--o{ goals : sets
    users ||--o{ notes : writes
    users ||--o{ focus_sessions : logs
    users ||--o{ feedback : "submits (NULL when anonymous)"
    goals ||--o{ tasks : groups

    users {
        int id PK
        string full_name
        string username UK
        string email UK
        string password_hash
        bool is_admin
        string theme
        string timezone
        datetime created_at
    }
    notifications {
        int id PK
        int user_id FK
        string title
        text description
        string message
        string category
        string link
        string dedupe_key
        bool read
        datetime read_at
        datetime created_at
    }
    feedback {
        int id PK
        int user_id FK "Nullable for anonymity"
        string dedupe_fingerprint
        string idempotency_key UK
        bool is_anonymous
        int overall_rating
        int ease_of_use_rating
        int features_rating
        int performance_rating
        text liked_features
        string liked_other
        text improvement_areas
        string improvement_other
        text suggestions
        string recommendation
        datetime created_at
    }
```

Key indexes:
- `ix_tasks_user_id` on `tasks(user_id)`
- `ix_calendar_events_user_id` on `calendar_events(user_id)`
- `ix_notifications_user_read_created` on `notifications(user_id, read, created_at)` and unique constraint `uq_notifications_user_dedupe(user_id, dedupe_key)`
- `ix_feedback_created_at`, `ix_feedback_overall_rating`, `ix_feedback_user_id`, and `ix_feedback_fingerprint_created(dedupe_fingerprint, created_at)`

---

## 11. Installation Requirements

- Python `3.10` or higher
- `pip`
- Virtual environment support (`venv`)
- For production PostgreSQL: a provisioned PostgreSQL database (Neon, Supabase, RDS, etc.)

---

## 12. Prerequisites

Verify Python and pip are available:
```bash
python --version
pip --version
```

---

## 13. Local Development Setup

1. Navigate to the repository root (`Planova---Task-Planner-main`).
2. Create and activate a virtual environment:
   **Windows (PowerShell):**
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```
   **macOS / Linux:**
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Create `.env` from `.env.example`:
   ```powershell
   Copy-Item .env.example .env
   ```
5. Apply database migrations:
   ```powershell
   $env:FLASK_APP = "backend:create_app"
   flask db upgrade
   ```

---

## 14. Environment Variables

Configure these variables in `.env` locally or in Vercel Project Settings:

| Variable | Required | Default | Description |
| :--- | :--- | :--- | :--- |
| `SECRET_KEY` | Yes (Prod) | Dev fallback | Cryptographic key for session cookies and HMAC deduplication fingerprints |
| `DATABASE_URL` | Yes (Prod) | `sqlite:///.../instance/planova.db` | Database connection URI (`postgresql://...` in production) |
| `FLASK_ENV` | No | `development` | Set to `production` in deployed environments |
| `SESSION_COOKIE_SECURE` | No | `0` (auto `1` in prod) | Forces HTTPS-only session cookies when `1` / `true` |
| `CORS_ORIGINS` | No | Empty | Comma-separated list of allowed CORS origins |
| `MAX_CONTENT_LENGTH` | No | `1048576` | Max request payload size in bytes (1 MB default) |

---

## 15. Database Configuration

- Run all pending schema migrations:
  ```powershell
  $env:FLASK_APP = "backend:create_app"
  flask db upgrade
  ```
- Promote an existing user account to administrator (no hardcoded admin credentials):
  ```powershell
  $env:FLASK_APP = "backend:create_app"
  flask promote-admin <username>
  ```

---

## 16. Running the Frontend

Because Planova serves Jinja2 templates and static assets directly from Flask (locally) and via `@vercel/static` routes (on Vercel), there is no separate frontend dev server or Node build step. Once the Flask backend is running, open `http://127.0.0.1:5000`.

---

## 17. Running the Backend

Start the local Flask development server from the repository root:
```powershell
$env:FLASK_APP = "backend:create_app"
flask run --host 127.0.0.1 --port 5000
```
Or run directly via `backend/app.py`:
```powershell
python backend/app.py
```

---

## 18. API Documentation

### Authentication (`/api/auth`)
- `POST /api/auth/register` — `{ full_name, username, email, password }` → `201`
- `POST /api/auth/login` — `{ username, password }` (JSON or form) → `200`
- `GET|POST /api/auth/logout` — Clears session and redirects to `/api/auth/login`

### Health & Dashboard
- `GET /api/health` — Returns `{"status": "ok"}` (`200`)
- `GET /summary` — Returns dashboard stats, priority breakdown, `todays_focus`, `upcoming_deadlines`, and `weekly` trend (`200`, auth required)

### Tasks (`/api/tasks`)
- `GET /api/tasks/categories` — Returns default + user custom categories
- `GET /api/tasks/` — Query params: `filter`, `from_date`, `to_date`, `status`, `priority`, `category`, `search`, `sort`, `dir`
- `POST /api/tasks/` — Creates a task (`title`, `description`, `priority`, `status`, `category`, `start_date`, `deadline`)
- `PATCH /api/tasks/<id>` — Partial update with ownership and date validation
- `DELETE /api/tasks/<id>` — Deletes user-owned task

### Calendar (`/api/calendar`)
- `GET /api/calendar/events?start=YYYY-MM-DD&end=YYYY-MM-DD` — Combined standalone events + task deadlines
- `GET /api/calendar/upcoming` — Next 10 upcoming events/deadlines
- `POST /api/calendar/events` — Creates standalone calendar event
- `PATCH /api/calendar/events/<id>` — Updates standalone event
- `DELETE /api/calendar/events/<id>` — Deletes standalone event

### Notifications (`/api/notifications`)
- `GET /api/notifications/?limit=20` — Syncs real task alerts and returns `{ notifications, unread_count }`
- `PATCH|POST /api/notifications/<id>/read` — Marks a single notification read
- `POST /api/notifications/mark-all-read` — Marks all user notifications read

### Feedback & Admin Analytics
- `GET /api/feedback/options` — Returns rating criteria metadata and selectable choices
- `POST /api/feedback/` — Submits validated feedback:
  ```json
  {
    "overall_rating": 5,
    "ease_of_use_rating": 4,
    "features_rating": 5,
    "performance_rating": 4,
    "liked_features": ["Dashboard & Today's Focus", "Calendar & Deadline Sync"],
    "liked_other": null,
    "improvement_areas": ["Notifications & Reminders"],
    "improvement_other": null,
    "suggestions": "Optional suggestions up to 2000 characters",
    "recommendation": "Yes",
    "is_anonymous": true,
    "idempotency_key": "uuid-v4"
  }
  ```
- `GET /api/admin/feedback/analytics?granularity=day|week|month&page=1&per_page=10` — Admin-only (`401` if unauthenticated, `403` if non-admin)

### Profile & Account Settings (`/profile`, `/api/profile`)
- `GET /api/profile/` — Returns current user's profile (`full_name`, `username`, `email`, `date_of_birth`)
- `PATCH /api/profile/` — Updates profile fields with validation, uniqueness checks, and idempotency protection
- `DELETE /api/profile/` — Verifies password confirmation, deletes user and owned data, anonymizes feedback, and invalidates session

---

## 19. Authentication and Authorization

- Passwords are hashed using `werkzeug.security.generate_password_hash` and verified with `check_password_hash`.
- Sessions are stored in signed `HttpOnly` cookies (`SameSite=Lax`, `Secure=True` in production).
- `@login_required` protects all dashboard, task, calendar, notification, and feedback routes.
- `@admin_required` enforces `g.current_user.is_admin` on the backend for both `/admin/feedback` and `/api/admin/feedback/analytics`.

---

## 20. Notification System

- Replaces the header username pill beside `Logout` in [base.html](frontend/templates/base.html) with an interactive bell button and unread count badge.
- Notifications are stored per user in the `notifications` table and generated from genuine application events:
  - Overdue tasks and tasks due within 24 hours (deduplicated per day/task via `dedupe_key`).
  - Task completion milestones (1, 5, 10, 25, 50, 100 completed tasks).
  - Non-anonymous feedback submission confirmations.
- Users can mark individual items read or click **Mark All as Read**, with clear loading, error, and empty states.

---

## 21. Feedback Module

Located at `/feedback` ([feedback.html](frontend/templates/feedback.html) & [feedback.js](frontend/static/js/feedback.js)):
- **Overall Experience:** 1–5 star rating.
- **Exactly Three Individual Criteria (1–5 stars):**
  1. **Ease of Use** — *How easy is Planova to navigate and use?*
  2. **Features** — *How useful and effective are the features provided by Planova?*
  3. **Performance** — *How fast, smooth and reliable is the application?*
- **Preserved Components:** Multi-select liked features (`Other` input supported), multi-select improvement areas (`Other` input supported), Feature Requests / Additional Suggestions textarea (2000-char limit), recommendation (`Yes`, `Maybe`, `No`), and **Submit anonymously** toggle.
- **Anonymity Guarantee:** When `is_anonymous` is enabled, `user_id` is stored as `NULL`, an HMAC-SHA256 `dedupe_fingerprint` enforces duplicate cooldowns without exposing identity, and admin endpoints always render `"Anonymous"` with zero personal data.

---

## 22. Admin Analytics

Located at `/admin/feedback` ([admin_feedback.html](frontend/templates/admin_feedback.html) & [admin_analytics.js](frontend/static/js/admin_analytics.js)):
- Computes all metrics dynamically from valid database records (`1 <= rating <= 5`):
  - 5 summary cards: Overall Average, Total Responses, Ease of Use Average, Features Average, Performance Average.
  - 4 Chart.js charts: Star Rating Distribution, Feedback Trends Over Time (`day`/`week`/`month`), Most Appreciated Features, Most Requested Improvements.
  - Paginated recent comments list with HTML escaping and strict anonymity masking.

---

## 23. Testing Instructions

Run the complete automated `unittest` suite (22 tests across 5 test modules using isolated temporary SQLite databases):
```powershell
.\venv\Scripts\python.exe -m unittest discover -s tests -v
```
Verify Python bytecode compilation across all backend files:
```powershell
.\venv\Scripts\python.exe -m compileall -q api backend tests
```

---

## 24. Production Build

Planova uses Jinja2 templates and static CSS/JS assets with no JS bundler compilation step. To verify production readiness locally:
1. Run `pip install -r requirements.txt`.
2. Verify `api/index.py` imports cleanly (`python -c "import api.index; print(api.index.app)"`).
3. Run `flask db upgrade` against your target database.
4. Run the full test suite (`unittest discover -s tests -v`).

---

## 25. Vercel Deployment

1. Push the repository to GitHub (or deploy directly via Vercel CLI `vercel --prod`).
2. In **Vercel Project Settings → Environment Variables**, configure:
   - `SECRET_KEY` (a strong 32+ byte random string)
   - `DATABASE_URL` (a managed PostgreSQL URL, e.g., Neon or Supabase, with `?sslmode=require`)
   - `FLASK_ENV=production`
   - `SESSION_COOKIE_SECURE=1`
3. Vercel reads [vercel.json](vercel.json), serves `/static/*` from `frontend/static/*` via `@vercel/static`, and routes all dynamic routes to [api/index.py](api/index.py) via `@vercel/python`.
4. Run database migrations against your production `DATABASE_URL` before serving traffic:
   ```bash
   DATABASE_URL="postgresql://..." FLASK_APP=backend:create_app flask db upgrade
   ```

---

## 26. Backend Deployment Considerations

- **Why SQLite Cannot Persist on Vercel:** Vercel serverless functions run on an ephemeral, read-only filesystem (`/tmp` is wiped across cold starts and never shared across concurrent instances). Always configure an external managed PostgreSQL `DATABASE_URL` for Vercel deployments.
- **No Background Daemons:** Unused `APScheduler` was removed from dependencies because in-process schedulers do not survive across serverless invocations. Task deadline notifications are instead synchronized idempotently on request via `notification_service.py`.

---

## 27. Troubleshooting

- **`Access is denied` or `python` opens Microsoft Store on Windows:** Use the installed Python/Anaconda executable or project virtual environment (`.\venv\Scripts\python.exe`).
- **`OperationalError: no such table`:** Ensure migrations have been applied with `$env:FLASK_APP = "backend:create_app"; flask db upgrade`.
- **`403 Forbidden` on `/admin/feedback`:** Your user account does not have `is_admin=True`. Run `flask promote-admin <your_username>`.
- **Session logged out on every request in Vercel:** Verify `SECRET_KEY` is set consistently in Vercel Environment Variables and `SESSION_COOKIE_SECURE=1` is used over HTTPS.

---

## 28. Security Considerations

- **No Hardcoded Secrets:** `SECRET_KEY` and `DATABASE_URL` are read from environment variables.
- **RBAC Enforcement:** Admin routes enforce `@admin_required` server-side on both HTML and JSON endpoints.
- **Ownership Isolation:** Tasks, calendar events, and notifications strictly filter queries by `user_id = g.current_user.id`.
- **XSS & Injection Protection:** SQLAlchemy parameterized queries prevent SQL injection; Jinja2 autoescaping and client `document.createTextNode()` escaping prevent XSS; `sanitize_text()` strips control characters; `validate_hex_color()` blocks malformed CSS colors; security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`) are set on every response.
- **Anonymous Feedback Privacy:** Anonymous submissions set `user_id = NULL` and never expose submitter identity to admins.

---

## 29. Contribution Guidelines

1. Fork the repository and create a feature branch.
2. Make changes following the `backend/routes/` → `backend/services/` → `backend/models.py` separation.
3. Add or update unit/integration tests in `tests/`.
4. Run the full test suite (`python -m unittest discover -s tests -v`) before opening a Pull Request.

---

## 30. Future Improvements

- Build UI and endpoints for the existing placeholder models (`Goal`, `FocusSession`, `Note`) and `Task.recurrence_rule`.
- Add light/dark theme switching persisted to `User.theme`.
- Add CSV/JSON export on the Admin Feedback Analytics dashboard.
- Add optional email or Web Push delivery for urgent task deadline notifications.

---

## Author & Contact

- **Developed by:** Deep Raj Gupta
- **Gmail:** [deeprajgp25@gmail.com](mailto:deeprajgp25@gmail.com)
- **GitHub:** [https://github.com/DeepRajG25](https://github.com/DeepRajG25)
- **LinkedIn:** [https://www.linkedin.com/in/deep-raj-gupta/](https://www.linkedin.com/in/deep-raj-gupta/)
