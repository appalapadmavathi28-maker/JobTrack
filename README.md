# JobTrack – Personal Job Application Tracker

JobTrack is a clean, modern, beginner-friendly full-stack web application built with **Python Flask**, **SQLite**, **HTML**, **CSS**, and **JavaScript**. It helps job seekers organize applications, track statuses, monitor analytics on a visual dashboard, and stay ahead of upcoming interviews.

---

## Technologies Used

- **Backend:** Python 3.10+, Flask, Werkzeug (`werkzeug.security` for password hashing)
- **Database:** SQLite (`sqlite3`)
- **Frontend:** HTML5 (Jinja2 templates), CSS3, Vanilla JavaScript (HTML5 Canvas charts, live search, AJAX status updates)
- **Testing:** `pytest` (optional development dependency)

---

## Features

- **User Authentication**
  - User registration and login with server-side validation
  - Secure password hashing via `werkzeug.security`
  - Session-based authentication, CSRF protection, and secure logout
- **Interactive Dashboard**
  - Summary cards for **Total**, **Applied**, **Interview**, **Selected**, and **Rejected** applications
  - Interactive **Status Distribution** doughnut chart and **Monthly Activity** bar chart
  - Recent applications table and upcoming interviews preview
- **Full Job Management (CRUD)**
  - Add, view, edit, and delete job applications
  - Track company name, job role, location, salary, application date, interview date, status, and full job description
  - Inline status updates directly from the applications table or detail view
- **Search, Filter & Sort**
  - Search applications by company name or job role
  - Filter by status (`All`, `Applied`, `Interview`, `Selected`, `Rejected`)
  - Sort by newest applied, oldest applied, company name (A–Z), or upcoming interview
- **Interview Schedule**
  - Dedicated schedule page separating **Upcoming Interviews** (with countdown badges such as *Today*, *Tomorrow*, *In 3 days*) and **Past Interviews**
- **Responsive UI**
  - Clean white interface with purple and blue accents, collapsible mobile sidebar, and responsive table/card layouts

---

## Project Structure

```text
JobTrack/
├── app.py                  # Flask application factory, routes, validation & auth
├── database.py             # SQLite connection helper and schema initialization
├── requirements.txt        # Python dependencies
├── README.md               # Setup and usage guide
├── .gitignore              # Git ignore rules
├── instance/               # Auto-created folder storing jobtrack.db
├── static/
│   ├── css/
│   │   └── style.css       # Responsive stylesheet
│   └── js/
│       └── main.js         # Charts, live search, AJAX status updates & UI interactions
├── templates/
│   ├── base.html           # Authenticated workspace layout & sidebar
│   ├── auth_base.html      # Authentication page layout
│   ├── login.html          # Sign in page
│   ├── register.html       # Account registration page
│   ├── dashboard.html      # Analytics dashboard
│   ├── jobs.html           # All applications with search & filters
│   ├── job_form.html       # Add / Edit job application form
│   ├── job_detail.html     # Single application detail view
│   ├── interviews.html     # Interview schedule page
│   └── error.html          # Error page (403, 404, 500)
└── tests/
    └── test_app.py         # Automated test suite
```

---

## Prerequisites

- **Python 3.10+** installed on your machine
- `pip` (comes bundled with Python)

---

## Installation & Running Locally

### 1. Open a terminal in the project folder

```bash
cd JobTrack
```

### 2. Create and activate a virtual environment (recommended)

**On Windows (PowerShell):**
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

**On Windows (Command Prompt):**
```cmd
python -m venv venv
venv\Scripts\activate.bat
```

**On macOS / Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Run the application

```bash
python app.py
```

The SQLite database (`instance/jobtrack.db`) is created automatically on first launch.

### 5. Open in your browser

Visit:

```text
http://127.0.0.1:5000
```

Create a new account on the **Register** page, then start adding and tracking your job applications!

---

## Configuration (Optional)

JobTrack works out of the box with zero configuration, auto-generating `instance/jobtrack.db` and `instance/.secret_key` locally (both excluded from Git via `.gitignore`). You can optionally override these using environment variables:

- `JOBTRACK_SECRET_KEY` – Custom Flask session secret key (recommended for production deployments).
- `JOBTRACK_DB_PATH` – Custom file path for the SQLite database.

---

## Deploying on Render

1. Create a **Web Service** on Render connected to your GitHub repository.
2. Set the **Build Command**:
   ```bash
   pip install -r requirements.txt
   ```
3. Set the **Start Command**:
   ```bash
   gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --threads 4
   ```
4. Add a **Persistent Disk** mounted at `/var/data`.
5. Add these **Environment Variables**:
   - `JOBTRACK_SECRET_KEY` = *(generate a strong random value in Render)*
   - `JOBTRACK_DB_PATH` = `/var/data/jobtrack.db`
6. Set **Health Check Path** to `/healthz`.

---

## Running Automated Tests

If `pytest` is installed in your environment (`pip install pytest`), run:

```bash
pytest -v
```
