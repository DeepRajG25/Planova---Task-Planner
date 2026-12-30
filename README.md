<div align="center">
  <img src="frontend/static/img/planova-logo.svg" alt="Planova Logo" width="84" height="84" />
  <h1>Planova</h1>
  <p><strong>Plan Smarter. Prioritize Better. Get Things Done.</strong></p>
  <p>
    A full-stack task planning, calendar sync, notification, and feedback analytics platform built with Flask, SQLAlchemy, Vanilla JS, and Chart.js — ready for local development and Vercel serverless deployment.
  </p>

  <p>
    <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.10+" />
    <img src="https://img.shields.io/badge/Flask-3.0.3-000000?style=for-the-badge&logo=flask&logoColor=white" alt="Flask 3.0.3" />
    <img src="https://img.shields.io/badge/SQLAlchemy-ORM-D71F00?style=for-the-badge&logo=sqlalchemy&logoColor=white" alt="SQLAlchemy" />
    <img src="https://img.shields.io/badge/PostgreSQL-Production-4169E1?style=for-the-badge&logo=postgresql&logoColor=white" alt="PostgreSQL" />
    <img src="https://img.shields.io/badge/SQLite-Local%20Dev-003B57?style=for-the-badge&logo=sqlite&logoColor=white" alt="SQLite" />
    <img src="https://img.shields.io/badge/JavaScript-ES6%2B-F7DF1E?style=for-the-badge&logo=javascript&logoColor=black" alt="Vanilla JS" />
    <img src="https://img.shields.io/badge/Chart.js-Analytics-FF6384?style=for-the-badge&logo=chartdotjs&logoColor=white" alt="Chart.js" />
    <img src="https://img.shields.io/badge/Vercel-Serverless-000000?style=for-the-badge&logo=vercel&logoColor=white" alt="Vercel" />
  </p>

  <p>
    <a href="#-features">Features</a> &bull;
    <a href="#-architecture">Architecture</a> &bull;
    <a href="#-quick-start">Quick Start</a> &bull;
    <a href="#-api-reference">API</a> &bull;
    <a href="#-testing">Testing</a> &bull;
    <a href="#-vercel-deployment">Vercel Deploy</a> &bull;
    <a href="#-author--contact">Contact</a>
  </p>
</div>

---

## ✨ Features

| Module | What It Does |
| :--- | :--- |
| **📊 Smart Dashboard** | Live task counts, **Today's Focus** (top 5 urgency-ranked active tasks), **Upcoming Deadlines** (48h warning), **Priority Overview**, and a 7-day **Weekly Productivity** Chart.js bar chart. |
| **✅ Task Manager** | Full CRUD, 4 priorities (`P1 Critical` → `P4 Low`), custom categories, recurring tasks (`Daily`, `Weekly`, `Monthly`), `DD/MM/YYYY` date inputs, date validation (`deadline >= start_date`), quick filter tabs, date-range filtering, search, and multi-mode sorting. |
| **🔁 Scheduler & Meal Planner** | Reusable **Weekly Scheduler** (multiple weekdays in one routine, e.g. Mon/Wed/Fri), **Monthly Scheduler** (fixed day, last day, 1st–5th/last weekday, bi-monthly/custom intervals, leap-year safe), **Bulk Weekly Setup** with time-conflict detection, and a 7-day **Meal Planner** (`Breakfast`, `Lunch`, `Evening Snacks`, `Dinner`, `Custom Meal` with optional single-week overrides). Separate `Routine` & `RoutineOccurrence` tables (60–90 day idempotent rolling window) with Complete/Skip/Reset, Pause/Resume, and Edit future/series controls. |
| **📅 Calendar Sync** | Month, Week, and Day views combining standalone `CalendarEvent` items, yearly recurring **Birthday Reminders** (`🎂`), live task deadlines, **Scheduler routines** (`🔁`), and **Meal schedules** (`🍽`) without duplicating Task records. |
| **🔔 Notification Center** | Header bell & unread badge beside `Logout`, read/unread states, **Mark All as Read**, and deduplicated alerts for overdue/due-soon tasks, birthdays, completion milestones, and upcoming/missed routines & meals. |
| **🤝 CollabSpace** | Unified community & team collaboration hub (`/collabspace`): create/discover spaces, approval-based join requests, roles (`owner`, `admin`, `moderator`, `member`), feed (`Assignment`, `Exam`, `Announcement`, `Event`, `Resource`, `Discussion`) with pinning, acknowledgements, one-level comments & replies, secure file sharing (stored outside `static/`, validated extensions/MIME/size, membership-gated downloads), anonymous polls, shared tasks (List & Kanban + optional **Add to My Tasks**), projects with progress tracking, moderation/reporting, and activity history. Preserves existing **Connections** intact. |
| **🌓 Dark & Light Mode** | Header theme toggle (also on Sign In) with instant switching, `localStorage` persistence, and per-user backend persistence via `PATCH /api/profile/`. |
| **💬 Feedback & Suggestions** | **Overall Experience** (1–5★) + **3 criteria** (**Ease of Use**, **Features**, **Performance**), multi-select likes/improvements, suggestions, `Yes/Maybe/No` recommendation, anonymous mode, and duplicate prevention. |
| **📈 Admin Panel & Analytics** | Centralized Super Admin dashboard (`/admin`) extending existing **Feedback Analytics** (`/admin/feedback`): Overview KPIs (`DAU`, `WAU`, `MAU`, inactive/suspended users, DB health), User Management (search/filter/pagination, privacy-controlled usage counts, suspend/reactivate, role management with last-admin safeguard), Platform Analytics (growth, cohort retention), Feature Usage Analytics, CollabSpace Analytics, Productivity Insights (aggregate only — zero private titles/notes), centralized Reports & Moderation queue, **Notification Center** (platform-wide & targeted broadcasts, scheduled dispatch, live delivery/read counts), honest System Monitoring, and immutable Audit Logs. |
| **👤 Profile & Avatars** | 15 illustrated SVG avatars (randomly assigned on signup, changeable anytime), profile updates with toast popups, and password-confirmed account deletion. |

---

## 🧱 Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend** | Python `3.10+`, Flask `3.0.3`, Werkzeug `3.0.2`, `python-dotenv` `1.0.1` |
| **Database & ORM** | Flask-SQLAlchemy `3.1.1`, Flask-Migrate `4.0.7` (Alembic), SQLite (dev), `psycopg2-binary` `2.9.13` (PostgreSQL prod) |
| **Frontend** | HTML5, Jinja2, dark-themed CSS3, Vanilla JS (Fetch API), Chart.js (CDN) |
| **Deployment & QA** | Vercel (`@vercel/python` + `@vercel/static`), Python `unittest` (76 tests across 17 modules), Ruff |

---

## 🏗 Architecture

Planova separates HTTP controllers (`backend/routes/`), business logic (`backend/services/`), ORM models (`backend/models.py`), and UI templates/assets (`frontend/`) behind a single WSGI app factory (`backend:create_app`).

```mermaid
flowchart LR
    U["Browser (Jinja2 + Dark CSS + Vanilla JS)"] -->|HTML & JSON Fetch| R["Routes (backend/routes/)"]
    R --> S["Services (backend/services/)"]
    S --> M["Models & Validators (models.py)"]
    M --> DB[("SQLite (Local) / PostgreSQL (Vercel)")]
```

<details>
<summary><strong>📁 Project Folder Structure</strong> (click to expand)</summary>

```text
Planova---Task-Planner/
├── api/index.py                 # Vercel Python WSGI serverless entry point
├── backend/
│   ├── __init__.py              # App factory, ProxyFix, security/CORS headers, CLI
│   ├── app.py                   # Local WSGI entry point
│   ├── config.py                # Env config, postgres:// normalization, cookie flags
│   ├── errors.py                # Centralized JSON & HTML error handlers
│   ├── models.py                # SQLAlchemy ORM models & indexes
│   ├── validators.py            # Input sanitization & validation helpers
│   ├── requirements.txt         # Pinned Python dependencies
│   ├── routes/                  # auth, dashboard, tasks, scheduler, collabspace, calendar, connections, notifications, feedback, profile, admin
│   └── services/                # auth, task, scheduler, collabspace, connection, calendar, notification, broadcast, feedback, profile, admin, photo services
├── frontend/
│   ├── static/
│   │   ├── css/                 # style, navigation, scrollbars, scheduler, collabspace, admin
│   │   ├── img/                 # planova-logo.svg & avatars/avatar-01..15.svg
│   │   └── js/                  # theme, date-format, notifications, dashboard, tasks, scheduler, collabspace_*, calendar, connections, feedback, profile, admin_*
│   └── templates/               # base, login, dashboard, tasks, scheduler, calendar, connections, feedback, profile, error, collabspace/*, admin/*
├── migrations/versions/         # Alembic schema migrations
├── tests/                       # Automated regression tests
├── .env.example                 # Safe environment variable template
├── .vercelignore                # Excludes venv, .env, instance/, tests/ from Vercel bundle
├── requirements.txt             # Points to backend/requirements.txt
└── vercel.json                  # Static CDN + Python serverless routing
```

</details>

---

## ⚡ Quick Start

### 1. Setup & Install
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1        # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env } # Never overwrite an existing configuration
```

### 2. Initialize Database & Run
**Windows (PowerShell):**
```powershell
$env:FLASK_APP = "backend:create_app"
flask db upgrade
flask run --host 127.0.0.1 --port 5000
```
**macOS / Linux:**
```bash
export FLASK_APP=backend:create_app
flask db upgrade
flask run --host 127.0.0.1 --port 5000
```
*(Or run directly after setup with `python backend/app.py`.)*

Open **http://127.0.0.1:5000** in your browser.

*(Optional)* Manually promote or revoke a Super Admin (prevents revoking the last remaining Super Admin):
```powershell
flask promote-admin <username>
flask revoke-admin <username>
```

---

## ⚙ Environment Variables

| Variable | Required | Default | Purpose |
| :--- | :---: | :--- | :--- |
| `SECRET_KEY` | Prod | Dev fallback | Session cookie signing & HMAC deduplication |
| `DATABASE_URL` | Prod | `sqlite:///.../instance/planova.db` | PostgreSQL URI in prod (`postgres://` auto-normalized) |
| `FLASK_ENV` | No | `development` | Set `production` on Vercel |
| `SESSION_COOKIE_SECURE` | No | `0` (`1` in prod) | Enforces HTTPS-only cookies |
| `CORS_ORIGINS` | No | Empty | Comma-separated allowed origins |
| `CRON_SECRET` | Hosted cron | Empty | Random secret for the notification scheduler; server-side only |

---

## 🔌 API Reference

<details>
<summary><strong>View All Endpoints & Schema Overview</strong> (click to expand)</summary>

| Group | Endpoints |
| :--- | :--- |
| **Auth** | `POST /api/auth/register`, `POST /api/auth/login`, `GET/POST /api/auth/logout` |
| **Health & Summary** | `GET /api/health`, `GET /api/ready` (database and migration readiness), `GET /summary` |
| **Tasks** | `GET /api/tasks/categories`, `GET/POST /api/tasks/`, `PATCH/DELETE /api/tasks/<id>` |
| **Scheduler** | `GET /scheduler`, `GET /api/scheduler/options`, `GET /api/scheduler/overview`, `GET/POST /api/scheduler/routines`, `GET/PATCH/DELETE /api/scheduler/routines/<id>`, `POST /api/scheduler/routines/<id>/pause`, `POST /api/scheduler/routines/<id>/resume`, `POST /api/scheduler/routines/bulk`, `GET /api/scheduler/occurrences`, `PATCH /api/scheduler/occurrences/<id>`, `POST /api/scheduler/occurrences/<id>/complete`, `POST /api/scheduler/occurrences/<id>/skip`, `POST /api/scheduler/occurrences/<id>/reset`, `GET /api/scheduler/meals/weekly` |
| **CollabSpace** | `GET /collabspace`, `GET /collabspace/<id>`, `GET /api/collabspace/overview`, `GET /api/collabspace/discover`, `GET /api/collabspace/files`, `GET/POST /api/collabspace/spaces`, `GET/PATCH/DELETE /api/collabspace/spaces/<id>`, join requests, members & roles, posts/pin/acknowledge/comments, file upload/download/delete, polls/vote/close, projects, shared tasks & `add-to-my-tasks`, reports & moderation |
| **Calendar** | `GET/POST /api/calendar/events`, `PATCH/DELETE /api/calendar/events/<id>`, `GET/POST /api/calendar/birthdays`, `PATCH/DELETE /api/calendar/birthdays/<id>`, `GET /api/calendar/upcoming` |
| **Notifications** | `GET /api/notifications/`, `PATCH/POST /api/notifications/<id>/read`, `POST /api/notifications/mark-all-read` |
| **Feedback** | `GET /api/feedback/options`, `POST /api/feedback/` |
| **Profile** | `GET/PATCH/DELETE /api/profile/` |
| **Admin** | `GET /admin`, `GET /admin/feedback`, `GET /api/admin/feedback/analytics`, `GET /api/admin/overview`, `GET /api/admin/users`, `GET /api/admin/users/<id>`, `POST /api/admin/users/<id>/suspend`, `POST /api/admin/users/<id>/reactivate`, `PATCH /api/admin/users/<id>/role`, `GET /api/admin/analytics/platform`, `GET /api/admin/analytics/features`, `GET /api/admin/analytics/collabspace`, `GET /api/admin/analytics/productivity`, `GET /api/admin/moderation/reports`, `POST /api/admin/moderation/reports/<id>/resolve`, `GET/POST /api/admin/notifications/broadcasts`, `GET /api/admin/notifications/broadcasts/<id>`, `POST /api/admin/notifications/broadcasts/<id>/cancel`, `GET /api/admin/monitoring`, `GET /api/admin/audit-logs` |

**Core Tables (`backend/models.py`):** `users` (with `is_admin`, `is_suspended`, `last_login_at`, `last_active_at`, `date_of_birth`, `avatar`, `theme`, `notification_prefs`), `tasks` (`recurrence_*` columns), `routines`, `routine_occurrences`, `collab_spaces`, `collab_space_memberships`, `collab_space_join_requests`, `collab_space_posts`, `collab_post_acknowledgements`, `collab_post_comments`, `collab_space_files`, `collab_space_polls`, `collab_poll_options`, `collab_poll_votes`, `collab_projects`, `collab_shared_tasks`, `collab_personal_task_links`, `collab_space_reports`, `collab_space_activities`, `calendar_events`, `birthday_reminders`, `notifications` (`dedupe_key` unique per user), `notification_broadcasts`, `admin_audit_logs`, `analytics_events`, `feedback`, `connections`, `connection_requests`, `goals`, `notes`, `focus_sessions`.

</details>

---

## 🧪 Testing

```powershell
# Run full automated suite
.\venv\Scripts\python.exe -m unittest discover -s tests -v

# Syntax & lint verification
.\venv\Scripts\python.exe -m compileall -q api backend tests
ruff check --no-cache api backend tests
```

---

## ▲ Vercel Deployment

[vercel.json](vercel.json) serves `frontend/static/**` via `@vercel/static` (with `/favicon.ico` and cache headers) and routes all dynamic routes to [api/index.py](api/index.py) via `@vercel/python`.

### 1. Create the Supabase database

Create a Supabase project. In **Connect**, copy the shared transaction pooler URI (port `6543`) for Vercel and the session pooler URI (port `5432`) for manual migrations. Replace the password placeholder with the URL-encoded database password, and include `sslmode=require`. The exact host and username come from your Supabase project; do not guess them. Use the database owner supplied by Supabase for this deployment.

Planova uses its existing Flask login, not Supabase Auth or the public Data API. Do not expose database credentials or service keys to the browser. The latest PostgreSQL migration enables row-level security and revokes anonymous/authenticated table access; disable the Data API in Supabase if the project is dedicated to Planova and does not need it.

### 2. Run migrations from a private terminal

Generate two independent random secrets using `python -c "import secrets; print(secrets.token_hex(32))"` (run twice). Save one as `SECRET_KEY` and one as `CRON_SECRET` privately. In a fresh Windows Command Prompt, run:

```cmd
venv\Scripts\activate.bat
pip install -r requirements.txt
set "FLASK_APP=backend:create_app"
set "FLASK_ENV=production"
set "PLANOVA_DISABLE_SCHEDULER=1"
set /p "DATABASE_URL=Paste the Supabase session pooler URI: "
set /p "SECRET_KEY=Paste your generated application secret: "
python -m flask db upgrade
python -m flask db current
```

The expected migration head is `7b8c9d0e1f20`. Close this terminal after database administration; this keeps cloud environment variables separate from local development. Migrate before every deployment that adds schema changes, after backing up the target database. Never use `db stamp` to pretend an empty database is migrated. Your SQLite accounts and tasks are not copied by schema migrations; existing data needs a separate, verified migration/import if desired.

### 3. Configure Vercel

Import the GitHub repository, choose the repository root (`.`), and leave build/install overrides unset. The existing Vercel routes serve static files and the Flask API together; `.python-version` pins Python 3.12. Choose the closest function region to Supabase. Set these server-side environment variables for Production; use separate credentials for Preview if enabling previews.

| Variable | Value |
| --- | --- |
| `DATABASE_URL` | Supabase **transaction** pooler URI (port `6543`, TLS required) |
| `SECRET_KEY` | Generated random application secret (32+ characters) |
| `FLASK_ENV` | `production` |
| `SESSION_COOKIE_SECURE` | `1` |
| `CRON_SECRET` | Separate generated random cron secret |

Deploy from the Vercel dashboard. Open `/api/health` (HTTP 200) and `/api/ready` (HTTP 200, `ready`) on the deployed domain, then register/login, create a task, test calendar and CollabSpace uploads/downloads, and check notification cron logs. To promote the first admin after registering, use the same session-pooler migration terminal configuration and `python -m flask promote-admin USERNAME`.

### 4. Hosted limitations

- Local SQLite remains supported. The Vercel app requires PostgreSQL, secure session cookies and a strong secret; it uses a bounded SQLAlchemy connection pool.
- New CollabSpace attachments persist in PostgreSQL instead of Vercel's temporary filesystem. The hosted upload limit is 4 MiB; local uploads retain the 5 MiB limit. Legacy local attachments are readable locally but need an explicit import before cloud use. For large-scale file sharing, use private object storage and signed direct uploads rather than large database blobs.
- The scheduled notification cron defaults to daily at midnight UTC for Hobby compatibility. On a plan supporting hourly cron, restore `0 * * * *` in `vercel.json` and redeploy. Scheduled notifications/broadcasts can be delayed until the next cron run; foreground sync remains available where implemented.
- Keep `.env` and Vercel environment exports private. If any secret was committed previously, rotate it before deployment; deleting a file does not erase Git history.

Official references: [Supabase database connections](https://supabase.com/docs/guides/database/connecting-to-postgres), [Supabase row-level security](https://supabase.com/docs/guides/database/postgres/row-level-security), [Vercel Python runtime](https://vercel.com/docs/functions/runtimes/python), and [Vercel Function limits](https://vercel.com/docs/functions/limitations).

---

## 🛡 Security & Troubleshooting

- **Security:** `werkzeug` password hashing, `HttpOnly`/`SameSite` cookies, server-side `@login_required` & `@admin_required`, per-user query scoping, input sanitization (`validators.py`), XSS escaping, and `user_id = NULL` on anonymous feedback.
- **Common Fixes:**
  - *`no such table` error:* Run `$env:FLASK_APP = "backend:create_app"; flask db upgrade`.
  - *`403` on `/admin/feedback`:* Run `flask promote-admin <username>`.
  - *`python` opens Windows Store:* Use `.\venv\Scripts\python.exe`.

---

## 👨‍💻 Author & Contact

<div align="center">
  <p>Developed with ❤️ by <strong>Deep Raj Gupta</strong></p>
  <p>
    <a href="mailto:deeprajgp25@gmail.com">
      <img src="https://img.shields.io/badge/Gmail-deeprajgp25%40gmail.com-EA4335?style=for-the-badge&logo=gmail&logoColor=white" alt="Gmail" />
    </a>
    <a href="https://github.com/DeepRajG25">
      <img src="https://img.shields.io/badge/GitHub-DeepRajG25-181717?style=for-the-badge&logo=github&logoColor=white" alt="GitHub" />
    </a>
    <a href="https://www.linkedin.com/in/deep-raj-gupta/">
      <img src="https://img.shields.io/badge/LinkedIn-Deep%20Raj%20Gupta-0A66C2?style=for-the-badge&logo=linkedin&logoColor=white" alt="LinkedIn" />
    </a>
  </p>
</div>
