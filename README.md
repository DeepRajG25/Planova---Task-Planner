<div align="center">
  <img src="planova/static/img/planova-logo.svg" alt="Planova Logo" width="76" height="76" />
  <h1>Planova</h1>
  <h3>Plan Smarter. Prioritize Better. Get Things Done.</h3>
  <p>
    A full-stack productivity and priority-based task management platform built with Flask, SQLAlchemy, Vanilla JavaScript, and Chart.js — designed to help individuals organize responsibilities, manage deadlines, and track progress through an integrated dashboard and calendar.
  </p>

  <p>
    <img src="https://img.shields.io/badge/Python-3.x-1e3a8a?style=flat-square&logo=python&logoColor=white" alt="Python" />
    <img src="https://img.shields.io/badge/Flask-3.0.3-1e3a8a?style=flat-square&logo=flask&logoColor=white" alt="Flask 3.0.3" />
    <img src="https://img.shields.io/badge/SQLAlchemy-Flask--SQLAlchemy%203.1-2563eb?style=flat-square" alt="Flask-SQLAlchemy" />
    <img src="https://img.shields.io/badge/SQLite-Migrations%20via%20Alembic-2563eb?style=flat-square&logo=sqlite&logoColor=white" alt="SQLite" />
    <img src="https://img.shields.io/badge/Frontend-HTML5%20%7C%20CSS3%20%7C%20Vanilla%20JS-4f46e5?style=flat-square" alt="Frontend" />
    <img src="https://img.shields.io/badge/Charts-Chart.js-4f46e5?style=flat-square&logo=chartdotjs&logoColor=white" alt="Chart.js" />
  </p>
</div>

---

## Table of Contents

- [Project Overview](#project-overview)
- [Key Features](#key-features)
- [Screenshots](#screenshots)
- [Technology Stack](#technology-stack)
- [Project Architecture](#project-architecture)
- [Folder Structure](#folder-structure)
- [Installation and Setup](#installation-and-setup)
- [Application Usage Guide](#application-usage-guide)
- [Running Tests](#running-tests)
- [Future Enhancements](#future-enhancements)
- [Contribution Guidelines](#contribution-guidelines)
- [Learning Outcomes](#learning-outcomes)
- [Author and Acknowledgements](#author-and-acknowledgements)
- [License](#license)

---

## Project Overview

**Planova** is a web-based smart planning and productivity platform that brings daily task management, priority ranking, and schedule visibility together in one clean workspace.

### Why Planova Was Built
Many to-do apps either oversimplify tasks into flat checklists or overwhelm users with bloated enterprise workflows. Planova bridges that gap with a clean blue-and-white interface that emphasizes **what matters most today**, surfaces approaching and overdue deadlines, and automatically keeps task deadlines synchronized with a calendar.

### Who It Helps
Planova is designed as a **general-purpose productivity platform** — not exclusively a student planner — making it practical for:
- Working professionals managing project deliverables and meetings
- Freelancers and entrepreneurs balancing client work and personal commitments
- Students organizing coursework, assignments, and exam schedules
- Anyone looking to build consistent daily planning habits

---

## Key Features

All features listed below are implemented and verified in the current codebase.

### 1. Dashboard (`/` & `/summary`)
- **Personalized Welcome:** Greets the logged-in user by their registered full name (with username fallback) and displays the current date.
- **Dynamic Task Statistics:** Live database counts for **Total Tasks**, **Completed**, **Pending**, **Overdue**, **Critical Priority (active)**, and **High Priority (active)**.
- **Today's Focus:** Automatically surfaces up to 5 active tasks ranked in descending order of urgency (combining priority weight and deadline proximity), with one-click completion and click-to-edit modal support.
- **Upcoming Deadlines:** Lists the next 5 incomplete tasks with deadlines, highlights approaching deadlines (within 48 hours) and overdue tasks, and opens task details/editing on click.
- **Priority Overview:** Visual progress-bar breakdown showing task counts across all four priority levels (`Critical`, `High`, `Medium`, `Low`).
- **Weekly Productivity Overview:** Chart.js bar chart tracking tasks completed over the past 7 days using actual completion timestamps (`completed_at`), with a helpful empty state when no recent completions exist.

### 2. Task Management (`/tasks` & `/api/tasks/`)
- **Full CRUD:** Create, view, edit (via modal), complete, and delete tasks (with confirmation prompt and toast feedback).
- **Rich Task Fields:** Title, optional description, **Start Date**, **Deadline Date**, optional **Deadline Time**, **Status** (`Pending`, `In Progress`, `Completed`), **Priority**, and **Category**.
- **Task Categories:** Built-in categories (`Academics`, `Personal`, `Work`, `Projects`, `Health`, `Other`) plus support for creating custom categories and filtering by category.
- **Date Validation:** Prevents saving deadlines earlier than the task's start date.
- **Search & Date-Wise Filtering:** Filter via quick tabs (`All Tasks`, `Today`, `Upcoming`, `Overdue`, `High Priority`, `Completed`), priority dropdown, category dropdown, keyword search, and custom `From` / `To` date-range inputs.
- **Smart Task Sorting:**
  - `Most Urgent First` (predictable rule-based urgency score combining priority and deadline proximity)
  - `Newest First` / `Oldest First`
  - `Highest Priority First` / `Lowest Priority First`
  - `Nearest Deadline First` (undated tasks placed last)
  - `Recently Updated`

### 3. Four-Level Priority System

| Level | Code | Color | Intended Usage |
| :--- | :--- | :--- | :--- |
| **Critical** | `P1` | Red (`#dc2626`) | Immediate blockers and urgent high-impact deadlines |
| **High** | `P2` | Orange (`#ea580c`) | Important tasks requiring prompt attention |
| **Medium** | `P3` | Blue (`#2563eb`) | Standard daily responsibilities *(default)* |
| **Low** | `P4` | Green (`#16a34a`) | Flexible or lower-urgency items |

Priority colors remain consistent across task badges, dashboard progress bars, and calendar task items.

### 4. Calendar & Scheduling (`/calendar` & `/api/calendar/`)
- **Multi-View Calendar:** Switch between **Month**, **Week**, and **Day** views with **Prev**, **Today**, and **Next** navigation.
- **Independent Event Management:** Add, edit, and delete standalone `CalendarEvent` entries with title, description, start/end date-time, category, and custom color.
- **Live Task Deadline Synchronization:** Tasks with deadlines appear automatically on the calendar without creating duplicate `calendar_events` rows; updating a task's deadline immediately updates its position on the calendar.
- **Upcoming Sidebar & Quick Actions:** Shows upcoming events and active task deadlines chronologically, and lets users mark tasks completed directly from the calendar preview modal.

### 5. Authentication & Data Isolation (`/api/auth/`)
- **Secure Accounts:** Registration with Full Name, Username, Email, and Password hashed via `werkzeug.security`.
- **Session Protection:** Protected routes (`@login_required`) and strict `user_id` ownership checks so each user can only view or modify their own tasks and events.

---

## Screenshots

> **Note:** Screenshot image files are not yet committed to the repository. Once you capture screenshots of the running app, place them at the paths below (for example under `docs/screenshots/`) so GitHub renders them automatically.

### Dashboard
![Planova Dashboard](docs/screenshots/dashboard.png)
*Placeholder path: `docs/screenshots/dashboard.png` — Personalized welcome, 6 task stat cards, Today's Focus, Upcoming Deadlines, Priority Overview, and Weekly Productivity chart.*

### Task Management
![Planova Tasks](docs/screenshots/tasks.png)
*Placeholder path: `docs/screenshots/tasks.png` — Task creation with 4-level priority, categories, start/deadline dates, date-wise filter tabs, and smart sorting.*

### Calendar & Scheduling
![Planova Calendar](docs/screenshots/calendar.png)
*Placeholder path: `docs/screenshots/calendar.png` — Month/Week/Day calendar views with priority color-coded tasks, standalone events, and Upcoming sidebar.*

---

## Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend** | Python 3, Flask `3.0.3`, Werkzeug `3.0.2`, python-dotenv `1.0.1` |
| **ORM & Migrations** | Flask-SQLAlchemy `3.1.1`, Flask-Migrate `4.0.7` (Alembic) |
| **Database** | SQLite (default via `DATABASE_URL=sqlite:///planova.db`, migration-ready for PostgreSQL) |
| **Frontend** | HTML5, Jinja2 Templates, CSS3, Vanilla JavaScript (ES6+ Fetch API) |
| **Data Visualization** | Chart.js (CDN) |
| **Testing & Tooling** | Python `unittest`, Git, GitHub |

> `APScheduler==3.10.4` is included in `planova/requirements.txt` in preparation for upcoming background reminder scheduling.

---

## Project Architecture

Planova follows a modular Flask **Application Factory** architecture (`create_app()`) with Blueprint-based route separation, Jinja2 server-rendered pages, and JSON REST endpoints consumed asynchronously by Vanilla JavaScript modules.

```mermaid
flowchart TD
    User["User Browser (HTML5 / CSS3 / Vanilla JS)"] -->|Page Requests| Templates["Jinja2 Templates (base, login, dashboard, tasks, calendar)"]
    User -->|Fetch JSON API| Routes

    subgraph Backend ["Flask Application (planova.planova:create_app)"]
        Routes["Flask Blueprints"]
        Auth["auth.py (/api/auth/* & @login_required)"]
        Dash["dashboard.py (/, /tasks, /summary)"]
        Tasks["tasks.py (/api/tasks/* & Urgency Scoring)"]
        Cal["calendar.py (/calendar & /api/calendar/*)"]
        Models["SQLAlchemy ORM Models (User, Task, CalendarEvent)"]

        Routes --> Auth
        Routes --> Dash
        Routes --> Tasks
        Routes --> Cal
        Auth --> Models
        Dash --> Models
        Tasks --> Models
        Cal --> Models
    end

    Models -->|SQLAlchemy + Alembic Migrations| DB[("SQLite DB (instance/planova.db)")]
```

### How Key Modules Interact
- **Frontend ↔ Backend:** Pages load via Jinja2 templates, then module scripts (`dashboard.js`, `tasks.js`, `calendar.js`) fetch JSON from `/summary`, `/api/tasks/`, and `/api/calendar/*` without full-page reloads.
- **Tasks ↔ Calendar Sync:** Rather than duplicating tasks into `calendar_events`, `/api/calendar/events` queries both standalone `CalendarEvent` records (`task_id IS NULL`) and `Task` records with a `deadline`, ensuring task edits never go out of sync.
- **Tasks ↔ Dashboard:** `/summary` aggregates live `Task` records using the shared `compute_urgency_score()` helper from `tasks.py` and `completed_at` timestamps for the 7-day productivity chart.

---

## Folder Structure

```text
Planova---Task-Planner/
├── .env.example                                   # Template for environment variables
├── .gitignore                                     # Excludes .env, venv/, instance/, and cache files
├── README.md                                      # Project documentation
├── migrations/                                    # Alembic / Flask-Migrate database migrations
│   ├── alembic.ini
│   ├── env.py
│   ├── README
│   ├── script.py.mako
│   └── versions/
│       ├── 6358c0ea40ec_initial_schema.py         # Initial schema (users, tasks, calendar_events, etc.)
│       ├── 2a80a2e5aa2b_add_user_full_name.py     # Adds full_name to users
│       └── 402f0758e0c1_add_task_category_updated_at_completed_.py
└── planova/
    ├── app.py                                     # Local WSGI/dev entry point
    ├── requirements.txt                           # Python package dependencies
    ├── planova/                                   # Core Flask application package
    │   ├── __init__.py                            # App factory, SQLAlchemy/Migrate init, Blueprints
    │   ├── config.py                              # Loads .env config and database URI
    │   ├── models.py                              # ORM models (User, Task, CalendarEvent, etc.)
    │   └── routes/
    │       ├── auth.py                            # Registration, login, logout, @login_required
    │       ├── dashboard.py                       # Dashboard page, /summary API, /tasks page
    │       ├── tasks.py                           # Task CRUD, categories, filters, urgency sorting
    │       └── calendar.py                        # Calendar views, event CRUD, task-deadline sync
    ├── static/
    │   ├── css/style.css                          # Responsive blue-and-white theme & components
    │   ├── img/planova-logo.svg                   # Custom Planova SVG logo & favicon
    │   └── js/
    │       ├── dashboard.js                       # Dashboard widgets & Chart.js integration
    │       ├── tasks.js                           # Task form, filter tabs, sorting, edit modal
    │       └── calendar.js                        # Month/Week/Day calendar & event/task modals
    ├── templates/
    │   ├── base.html                              # Shared navbar, logo, toast container, footer
    │   ├── login.html                             # Sign-in and registration forms
    │   ├── dashboard.html                       # Dashboard view & quick-edit modal
    │   ├── tasks.html                           # Task management page & edit modal
    │   └── calendar.html                        # Calendar grid, upcoming sidebar & modals
    └── tests/
        └── test_app.py                            # Automated unittest suite
```

---

## Installation and Setup

### 1. Prerequisites
- Python **3.10+** installed
- `pip` and `git` installed

### 2. Clone the Repository
```bash
git clone https://github.com/DeepRajG25/Planova---Task-Planner.git
cd Planova---Task-Planner
```

### 3. Create and Activate a Virtual Environment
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

### 4. Install Dependencies
```bash
pip install -r planova/requirements.txt
```

### 5. Configure Environment Variables
Copy `.env.example` to `.env` in the repository root and replace `SECRET_KEY` with your own secure random key:

**Windows (PowerShell):**
```powershell
Copy-Item .env.example .env
```

**macOS / Linux:**
```bash
cp .env.example .env
```

Example `.env` structure (do not commit `.env` to version control):
```env
SECRET_KEY=replace-with-a-long-random-secret-key
DATABASE_URL=sqlite:///planova.db
```

### 6. Initialize / Upgrade the Database
Run Flask-Migrate to create `instance/planova.db` with all tables and migrations:

**Windows (PowerShell):**
```powershell
$env:FLASK_APP = "planova.planova:create_app"
flask db upgrade
```

**macOS / Linux:**
```bash
export FLASK_APP=planova.planova:create_app
flask db upgrade
```

### 7. Start the Development Server
```bash
flask run --host 127.0.0.1 --port 5000
```

### 8. Open the Application
Visit **[http://127.0.0.1:5000](http://127.0.0.1:5000)** in your browser.

---

## Application Usage Guide

1. **Create an Account & Sign In:**
   Open `http://127.0.0.1:5000`, click **Register**, enter your **Full Name**, username, email, and password, then sign in.
2. **Explore the Dashboard:**
   View your personalized welcome header, live task counts, **Today's Focus**, **Upcoming Deadlines**, **Priority Overview**, and **Weekly Productivity Overview**. Click any task card in Focus or Upcoming Deadlines to inspect or update it directly.
3. **Create & Prioritize Tasks:**
   Go to **Tasks**, enter a title and optional description, choose a priority (`Critical (P1)` through `Low (P4)`), pick a category (or choose `+ Custom category...`), and set optional Start Date and Deadline Date/Time.
4. **Filter & Sort:**
   Use the quick filter tabs (`Today`, `Upcoming`, `Overdue`, `High Priority`, `Completed`), priority/category dropdowns, `From` / `To` date range, search box, or sort selector (including `Most Urgent First`).
5. **Track Completion:**
   Check the checkbox beside any task to mark it completed — the Dashboard stats, Today's Focus, Upcoming Deadlines, and Weekly Chart update automatically.
6. **Manage Calendar & Schedule:**
   Open **Calendar** to view all task deadlines automatically color-coded by priority alongside standalone events. Switch between **Month**, **Week**, and **Day** views, click any date number or **+ Add Event** to schedule an event, or click an existing item to edit/delete it.

---

## Running Tests

Planova includes an automated `unittest` suite in `planova/tests/test_app.py` that uses an isolated temporary SQLite database (leaving your local `instance/planova.db` untouched):

```bash
python -m unittest discover -s planova/tests -v
```

---

## Future Enhancements

The database schema already includes foundational models (`Goal`, `Notification`, `FocusSession`, `Note`, and `Task.recurrence_rule`) to support upcoming phases:

- **Subtasks:** Break parent tasks into smaller checkable subtasks with automatic completion progress.
- **Recurring Tasks:** Generate scheduled `Daily`, `Weekly`, and `Monthly` task occurrences without duplicates.
- **Deadline Reminders & Notifications:** Backend-scheduled deadline alerts via APScheduler and an in-app notification center.
- **Productivity Score & Goal Tracking:** Overall completion percentage widget and task-linked goal progress tracking.
- **Smart Priority Suggestions:** Rule-based prompts suggesting priority upgrades when deadlines approach.
- **Focus Mode & Timer:** Distraction-free single-task workspace with a configurable Pomodoro-style timer.
- **Calendar Enhancements:** Daily agenda drawer and drag-and-drop task deadline rescheduling.
- **Personalization Settings:** Dark mode toggle, working hours, and timezone preferences.

---

## Contribution Guidelines

Contributions, bug reports, and suggestions are welcome:

1. **Fork** the repository on GitHub.
2. **Create a feature branch:**
   ```bash
   git checkout -b feature/your-feature-name
   ```
3. **Make your changes** and run the test suite (`python -m unittest discover -s planova/tests -v`).
4. **Commit your changes:**
   ```bash
   git commit -m "Add: concise description of your change"
   ```
5. **Push to your fork** and **open a Pull Request** describing what changed and why.

---

## Learning Outcomes

Building Planova demonstrates core full-stack software engineering practices:
- **Flask Application Factory & Blueprints:** Clean modular separation across auth, dashboard, tasks, and calendar modules.
- **Relational Database Design & Migrations:** Modeling user-owned entities with SQLAlchemy and evolving schemas safely via Alembic (`Flask-Migrate`) without losing existing data.
- **RESTful JSON APIs & Asynchronous UI:** Building validated JSON endpoints consumed cleanly via the browser `fetch()` API and DOM updates without heavy frontend frameworks.
- **Date Handling & Algorithmic Ranking:** Validating date ranges, avoiding premature same-day overdue flags, and ranking tasks with a deterministic multi-factor urgency score.
- **Authentication & Data Isolation:** Password hashing, session management, and per-user query scoping.
- **Automated Integration Testing:** Verifying API contracts, database persistence, and user isolation using isolated test databases.

---

## Author and Acknowledgements

- **Author:** Deep Raj Gupta
- **GitHub:** [https://github.com/DeepRajG25](https://github.com/DeepRajG25)

---

## License

This repository does not currently include a `LICENSE` file. Adding an **MIT License** (`LICENSE`) is recommended if you plan to share or distribute this project as open-source software.
