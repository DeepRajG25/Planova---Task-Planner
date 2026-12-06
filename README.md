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
| **✅ Task Manager** | Full CRUD, 4 priorities (`P1 Critical` → `P4 Low`), custom categories, date validation (`deadline >= start_date`), quick filter tabs, date-range filtering, search, and multi-mode sorting. |
| **📅 Calendar Sync** | Month, Week, and Day views combining standalone `CalendarEvent` items, yearly recurring **Birthday Reminders** (`🎂`), and live task deadlines. |
| **🔔 Notification Center** | Header bell & unread badge beside `Logout`, read/unread states, **Mark All as Read**, and deduplicated alerts for overdue/due-soon tasks and completion milestones. |
| **💬 Feedback & Suggestions** | **Overall Experience** (1–5★) + **3 criteria** (**Ease of Use**, **Features**, **Performance**), multi-select likes/improvements, suggestions, `Yes/Maybe/No` recommendation, anonymous mode, and duplicate prevention. |
| **📈 Admin Analytics** | Role-protected (`@admin_required`) dashboard with 5 summary cards, 4 Chart.js charts (star distribution, trends, top likes, top improvements), and paginated anonymous-safe comments. |
| **👤 Profile & Avatars** | 15 illustrated SVG avatars (randomly assigned on signup, changeable anytime), profile updates with toast popups, and password-confirmed account deletion. |

---

## 🧱 Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend** | Python `3.10+`, Flask `3.0.3`, Werkzeug `3.0.2`, `python-dotenv` `1.0.1` |
| **Database & ORM** | Flask-SQLAlchemy `3.1.1`, Flask-Migrate `4.0.7` (Alembic), SQLite (dev), `psycopg2-binary` `2.9.13` (PostgreSQL prod) |
| **Frontend** | HTML5, Jinja2, dark-themed CSS3, Vanilla JS (Fetch API), Chart.js (CDN) |
| **Deployment & QA** | Vercel (`@vercel/python` + `@vercel/static`), Python `unittest` (30 tests), Ruff |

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
Planova---Task-Planner-main/
├── api/index.py                 # Vercel Python WSGI serverless entry point
├── backend/
│   ├── __init__.py              # App factory, ProxyFix, security/CORS headers, CLI
│   ├── app.py                   # Local WSGI entry point
│   ├── config.py                # Env config, postgres:// normalization, cookie flags
│   ├── errors.py                # Centralized JSON & HTML error handlers
│   ├── models.py                # SQLAlchemy ORM models & indexes
│   ├── validators.py            # Input sanitization & validation helpers
│   ├── requirements.txt         # Pinned Python dependencies
│   ├── routes/                  # auth, dashboard, tasks, calendar, notifications, feedback, profile, admin
│   └── services/                # auth, task, calendar, notification, feedback, profile services
├── frontend/
│   ├── static/
│   │   ├── css/style.css        # Responsive dark-themed UI styles
│   │   ├── img/                 # planova-logo.svg & avatars/avatar-01..15.svg
│   │   └── js/                  # notifications, dashboard, tasks, calendar, feedback, profile, admin_analytics
│   └── templates/               # base, login, dashboard, tasks, calendar, feedback, profile, admin_feedback, error
├── migrations/versions/         # Non-destructive Alembic schema migrations
├── tests/                       # 30 automated tests across 6 test modules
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
Copy-Item .env.example .env       # macOS/Linux: cp .env.example .env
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

*(Optional)* Promote a registered user to admin:
```powershell
flask promote-admin <username>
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

---

## 🔌 API Reference

<details>
<summary><strong>View All Endpoints & Schema Overview</strong> (click to expand)</summary>

| Group | Endpoints |
| :--- | :--- |
| **Auth** | `POST /api/auth/register`, `POST /api/auth/login`, `GET/POST /api/auth/logout` |
| **Health & Summary** | `GET /api/health`, `GET /summary` |
| **Tasks** | `GET /api/tasks/categories`, `GET/POST /api/tasks/`, `PATCH/DELETE /api/tasks/<id>` |
| **Calendar** | `GET/POST /api/calendar/events`, `PATCH/DELETE /api/calendar/events/<id>`, `GET/POST /api/calendar/birthdays`, `PATCH/DELETE /api/calendar/birthdays/<id>`, `GET /api/calendar/upcoming` |
| **Notifications** | `GET /api/notifications/`, `PATCH/POST /api/notifications/<id>/read`, `POST /api/notifications/mark-all-read` |
| **Feedback** | `GET /api/feedback/options`, `POST /api/feedback/` |
| **Profile** | `GET/PATCH/DELETE /api/profile/` |
| **Admin** | `GET /admin/feedback`, `GET /api/admin/feedback/analytics?granularity=day\|week\|month&page=1` |

**Core Tables (`backend/models.py`):** `users` (with `is_admin`, `date_of_birth`, `avatar`), `tasks`, `calendar_events`, `birthday_reminders` (`reminder_days` JSON + yearly recurrence), `notifications` (`dedupe_key` unique per user), `feedback` (`user_id` nullable for true anonymity + `idempotency_key`), `goals`, `notes`, `focus_sessions`.

</details>

---

## 🧪 Testing

```powershell
# Run full automated suite (35 tests across 6 modules)
.\venv\Scripts\python.exe -m unittest discover -s tests -v

# Syntax & lint verification
.\venv\Scripts\python.exe -m compileall -q api backend tests
ruff check --no-cache api backend tests
```

---

## ▲ Vercel Deployment

[vercel.json](vercel.json) serves `frontend/static/**` via `@vercel/static` (with `/favicon.ico` and cache headers) and routes all dynamic routes to [api/index.py](api/index.py) via `@vercel/python`.

1. **Provision PostgreSQL** (Neon, Supabase, etc.) — Vercel's serverless filesystem is read-only/ephemeral, so SQLite cannot persist in production (`backend/__init__.py` blocks SQLite if `VERCEL=1`).
2. **Set Vercel Environment Variables:** `SECRET_KEY`, `DATABASE_URL` (`postgresql://...?sslmode=require`), `FLASK_ENV=production`, `SESSION_COOKIE_SECURE=1`.
3. **Run Production Migrations:**
   ```bash
   DATABASE_URL="postgresql://..." FLASK_APP=backend:create_app flask db upgrade
   ```
4. **Deploy:** Connect your GitHub repo in Vercel or run `vercel --prod`.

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
