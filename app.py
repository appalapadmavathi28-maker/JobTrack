"""JobTrack – Personal Job Application Tracker (Flask Application)."""

from __future__ import annotations

import hmac
import logging
import os
import re
import secrets
import sqlite3
from datetime import date, datetime, timedelta
from functools import wraps
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from flask import (
    Flask,
    abort,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash, generate_password_hash

from database import get_db_connection, get_db_path, init_db

VALID_STATUSES = ("Applied", "Interview", "Selected", "Rejected")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
logger = logging.getLogger(__name__)


def _is_production() -> bool:
    """Return True when running in a production environment such as Render."""
    return (
        os.environ.get("RENDER", "").strip().lower() in ("1", "true", "yes")
        or os.environ.get("FLASK_ENV", "").strip().lower() == "production"
        or os.environ.get("JOBTRACK_ENV", "").strip().lower() == "production"
    )


def _load_or_create_secret_key(db_path: Path) -> str:
    """Return a persistent secret key for session signing."""
    env_key = (os.environ.get("JOBTRACK_SECRET_KEY") or "").strip()
    if env_key:
        return env_key

    if _is_production():
        logger.warning(
            "JOBTRACK_SECRET_KEY is not set; falling back to persistent key file alongside the database."
        )

    secret_file = db_path.parent / ".secret_key"
    secret_file.parent.mkdir(parents=True, exist_ok=True)
    if secret_file.exists():
        stored = secret_file.read_text(encoding="utf-8").strip()
        if stored:
            return stored

    generated = secrets.token_hex(32)
    secret_file.write_text(generated, encoding="utf-8")
    return generated


def _parse_iso_date(value: str) -> date | None:
    """Parse a YYYY-MM-DD date string, returning None if invalid."""
    if not value:
        return None
    try:
        return datetime.strptime(value.strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


def _is_safe_redirect(target: str | None) -> bool:
    """Allow redirects only to local relative paths."""
    if not target:
        return False
    parsed = urlparse(target)
    return not parsed.scheme and not parsed.netloc and target.startswith("/")


def _validate_job_form(form: Any) -> tuple[dict[str, Any], dict[str, str]]:
    """Validate and normalize job application form data."""
    company_name = (form.get("company_name") or "").strip()
    job_role = (form.get("job_role") or "").strip()
    location = (form.get("location") or "").strip()
    salary = (form.get("salary") or "").strip()
    application_date_raw = (form.get("application_date") or "").strip()
    interview_date_raw = (form.get("interview_date") or "").strip()
    status = (form.get("status") or "Applied").strip()
    job_description = (form.get("job_description") or "").strip()

    errors: dict[str, str] = {}

    if not company_name:
        errors["company_name"] = "Company name is required."
    elif len(company_name) > 120:
        errors["company_name"] = "Company name must be 120 characters or fewer."

    if not job_role:
        errors["job_role"] = "Job role is required."
    elif len(job_role) > 120:
        errors["job_role"] = "Job role must be 120 characters or fewer."

    if len(location) > 120:
        errors["location"] = "Location must be 120 characters or fewer."

    if len(salary) > 80:
        errors["salary"] = "Salary must be 80 characters or fewer."

    parsed_app_date = _parse_iso_date(application_date_raw)
    if not application_date_raw:
        errors["application_date"] = "Application date is required."
    elif parsed_app_date is None:
        errors["application_date"] = "Please enter a valid application date (YYYY-MM-DD)."

    parsed_interview_date = None
    if interview_date_raw:
        parsed_interview_date = _parse_iso_date(interview_date_raw)
        if parsed_interview_date is None:
            errors["interview_date"] = "Please enter a valid interview date (YYYY-MM-DD)."
        elif parsed_app_date and parsed_interview_date < parsed_app_date:
            errors["interview_date"] = "Interview date cannot be earlier than the application date."

    if status not in VALID_STATUSES:
        errors["status"] = "Please choose a valid application status."

    if len(job_description) > 5000:
        errors["job_description"] = "Job description must be 5000 characters or fewer."

    cleaned = {
        "company_name": company_name,
        "job_role": job_role,
        "location": location,
        "salary": salary,
        "application_date": application_date_raw,
        "interview_date": interview_date_raw or None,
        "status": status,
        "job_description": job_description,
    }
    return cleaned, errors


def _build_monthly_series(conn: sqlite3.Connection, user_id: int, months: int = 6) -> tuple[list[str], list[int]]:
    """Return month labels and application counts for the trailing N months."""
    today = date.today()
    month_keys: list[str] = []
    month_labels: list[str] = []

    year = today.year
    month = today.month
    for _ in range(months):
        key = f"{year:04d}-{month:02d}"
        label = datetime(year, month, 1).strftime("%b %Y")
        month_keys.append(key)
        month_labels.append(label)
        month -= 1
        if month == 0:
            month = 12
            year -= 1

    month_keys.reverse()
    month_labels.reverse()

    rows = conn.execute(
        """
        SELECT substr(application_date, 1, 7) AS ym, COUNT(*) AS total
        FROM job_applications
        WHERE user_id = ?
          AND substr(application_date, 1, 7) >= ?
        GROUP BY ym
        """,
        (user_id, month_keys[0]),
    ).fetchall()

    counts_map = {row["ym"]: row["total"] for row in rows}
    counts = [counts_map.get(k, 0) for k in month_keys]
    return month_labels, counts


def _interview_countdown(interview_date_str: str | None) -> tuple[str, str]:
    """Return a human-readable countdown label and badge tone for an interview date."""
    parsed = _parse_iso_date(interview_date_str or "")
    if parsed is None:
        return "", "neutral"

    delta = (parsed - date.today()).days
    if delta == 0:
        return "Today", "urgent"
    if delta == 1:
        return "Tomorrow", "soon"
    if delta > 1:
        return f"In {delta} days", "upcoming"
    if delta == -1:
        return "Yesterday", "past"
    return f"{abs(delta)} days ago", "past"


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    """Create and configure the JobTrack Flask application."""
    app = Flask(__name__)

    is_prod = _is_production() and not (test_config and test_config.get("TESTING"))
    db_path = Path(test_config["DATABASE"]) if test_config and "DATABASE" in test_config else get_db_path()
    app.config.from_mapping(
        SECRET_KEY=_load_or_create_secret_key(db_path),
        DATABASE=str(db_path),
        CSRF_ENABLED=True,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=is_prod,
        PREFERRED_URL_SCHEME="https" if is_prod else "http",
        PERMANENT_SESSION_LIFETIME=timedelta(days=7),
    )

    if test_config:
        app.config.update(test_config)

    # Trust Render's reverse proxy headers for HTTPS scheme and client IP
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_port=1)

    init_db(app.config["DATABASE"])

    @app.after_request
    def apply_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    def get_db() -> sqlite3.Connection:
        if "db" not in g:
            g.db = get_db_connection(app.config["DATABASE"])
        return g.db

    @app.teardown_appcontext
    def close_db(exception: BaseException | None = None) -> None:
        db = g.pop("db", None)
        if db is not None:
            db.close()

    def generate_csrf_token() -> str:
        token = session.get("_csrf_token")
        if not token:
            token = secrets.token_urlsafe(32)
            session["_csrf_token"] = token
        return token

    def validate_csrf() -> bool:
        if not app.config.get("CSRF_ENABLED", True):
            return True
        expected = session.get("_csrf_token")
        provided = request.form.get("csrf_token") or request.headers.get("X-CSRFToken")
        if not expected or not provided:
            return False
        return hmac.compare_digest(expected, provided)

    @app.before_request
    def load_logged_in_user() -> None:
        user_id = session.get("user_id")
        if user_id is None:
            g.user = None
            return
        g.user = get_db().execute(
            "SELECT id, full_name, email, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        if g.user is None:
            session.clear()

    @app.before_request
    def check_csrf_on_post() -> None:
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            if not validate_csrf():
                if request.is_json or request.headers.get("X-Requested-With") == "XMLHttpRequest":
                    abort(403, description="Invalid or missing CSRF token.")
                flash("Your session expired or the form token was invalid. Please try again.", "error")
                abort(403)

    def login_required(view):
        @wraps(view)
        def wrapped_view(**kwargs):
            if g.user is None:
                flash("Please sign in to access your JobTrack workspace.", "warning")
                return redirect(url_for("login", next=request.path))
            return view(**kwargs)

        return wrapped_view

    def get_user_job_or_404(job_id: int) -> sqlite3.Row:
        row = get_db().execute(
            "SELECT * FROM job_applications WHERE id = ? AND user_id = ?",
            (job_id, g.user["id"]),
        ).fetchone()
        if row is None:
            abort(404)
        return row

    @app.template_filter("format_date")
    def format_date_filter(value: str | None) -> str:
        parsed = _parse_iso_date(value or "")
        if parsed is None:
            return "—"
        return parsed.strftime("%b %d, %Y")

    @app.context_processor
    def inject_globals() -> dict[str, Any]:
        upcoming_count = 0
        if g.user is not None:
            today_str = date.today().isoformat()
            upcoming_count = get_db().execute(
                """
                SELECT COUNT(*) FROM job_applications
                WHERE user_id = ?
                  AND interview_date IS NOT NULL
                  AND TRIM(interview_date) != ''
                  AND interview_date >= ?
                """,
                (g.user["id"], today_str),
            ).fetchone()[0]

        return {
            "csrf_token": generate_csrf_token,
            "valid_statuses": VALID_STATUSES,
            "upcoming_interview_count": upcoming_count,
            "today_iso": date.today().isoformat(),
        }

    # ------------------------------------------------------------------
    # Authentication Routes
    # ------------------------------------------------------------------

    @app.route("/")
    def index():
        if g.user is not None:
            return redirect(url_for("dashboard"))
        return redirect(url_for("login"))

    @app.route("/register", methods=("GET", "POST"))
    def register():
        if g.user is not None:
            return redirect(url_for("dashboard"))

        form_data = {"full_name": "", "email": ""}
        errors: dict[str, str] = {}

        if request.method == "POST":
            full_name = (request.form.get("full_name") or "").strip()
            email = (request.form.get("email") or "").strip().lower()
            password = request.form.get("password") or ""
            confirm_password = request.form.get("confirm_password") or ""

            form_data = {"full_name": full_name, "email": email}

            if not full_name:
                errors["full_name"] = "Full name is required."
            elif len(full_name) < 2 or len(full_name) > 80:
                errors["full_name"] = "Full name must be between 2 and 80 characters."

            if not email:
                errors["email"] = "Email address is required."
            elif not EMAIL_PATTERN.match(email):
                errors["email"] = "Please enter a valid email address."

            if not password:
                errors["password"] = "Password is required."
            elif len(password) < 6:
                errors["password"] = "Password must be at least 6 characters long."

            if password != confirm_password:
                errors["confirm_password"] = "Passwords do not match."

            if not errors:
                db = get_db()
                existing = db.execute(
                    "SELECT id FROM users WHERE email = ?",
                    (email,),
                ).fetchone()
                if existing is not None:
                    errors["email"] = "An account with this email already exists."
                else:
                    cursor = db.execute(
                        "INSERT INTO users (full_name, email, password_hash) VALUES (?, ?, ?)",
                        (full_name, email, generate_password_hash(password)),
                    )
                    db.commit()
                    session.clear()
                    session.permanent = True
                    session["user_id"] = cursor.lastrowid
                    flash(f"Welcome to JobTrack, {full_name}! Your account is ready.", "success")
                    return redirect(url_for("dashboard"))

        return render_template("register.html", form_data=form_data, errors=errors)

    @app.route("/login", methods=("GET", "POST"))
    def login():
        if g.user is not None:
            return redirect(url_for("dashboard"))

        form_data = {"email": ""}
        errors: dict[str, str] = {}

        if request.method == "POST":
            email = (request.form.get("email") or "").strip().lower()
            password = request.form.get("password") or ""
            form_data = {"email": email}

            if not email:
                errors["email"] = "Email address is required."
            if not password:
                errors["password"] = "Password is required."

            if not errors:
                user = get_db().execute(
                    "SELECT * FROM users WHERE email = ?",
                    (email,),
                ).fetchone()
                if user is None or not check_password_hash(user["password_hash"], password):
                    errors["general"] = "Invalid email or password. Please try again."
                else:
                    session.clear()
                    session.permanent = True
                    session["user_id"] = user["id"]
                    flash(f"Welcome back, {user['full_name']}!", "success")
                    next_url = request.args.get("next")
                    if _is_safe_redirect(next_url):
                        return redirect(next_url)
                    return redirect(url_for("dashboard"))

        return render_template("login.html", form_data=form_data, errors=errors)

    @app.route("/logout", methods=("POST",))
    def logout():
        session.clear()
        flash("You have been logged out securely.", "info")
        return redirect(url_for("login"))

    # ------------------------------------------------------------------
    # Dashboard Route
    # ------------------------------------------------------------------

    @app.route("/dashboard")
    @login_required
    def dashboard():
        db = get_db()
        user_id = g.user["id"]

        status_rows = db.execute(
            """
            SELECT status, COUNT(*) AS count
            FROM job_applications
            WHERE user_id = ?
            GROUP BY status
            """,
            (user_id,),
        ).fetchall()

        counts = {status: 0 for status in VALID_STATUSES}
        for row in status_rows:
            if row["status"] in counts:
                counts[row["status"]] = row["count"]

        total_applications = sum(counts.values())

        recent_jobs = db.execute(
            """
            SELECT * FROM job_applications
            WHERE user_id = ?
            ORDER BY application_date DESC, id DESC
            LIMIT 5
            """,
            (user_id,),
        ).fetchall()

        today_str = date.today().isoformat()
        upcoming_rows = db.execute(
            """
            SELECT * FROM job_applications
            WHERE user_id = ?
              AND interview_date IS NOT NULL
              AND TRIM(interview_date) != ''
              AND interview_date >= ?
            ORDER BY interview_date ASC, id ASC
            LIMIT 5
            """,
            (user_id, today_str),
        ).fetchall()

        upcoming_interviews = []
        for row in upcoming_rows:
            item = dict(row)
            countdown_label, countdown_tone = _interview_countdown(row["interview_date"])
            item["countdown_label"] = countdown_label
            item["countdown_tone"] = countdown_tone
            upcoming_interviews.append(item)

        monthly_labels, monthly_counts = _build_monthly_series(db, user_id, months=6)

        chart_data = {
            "status_labels": list(VALID_STATUSES),
            "status_counts": [counts[s] for s in VALID_STATUSES],
            "monthly_labels": monthly_labels,
            "monthly_counts": monthly_counts,
        }

        return render_template(
            "dashboard.html",
            total_applications=total_applications,
            counts=counts,
            recent_jobs=recent_jobs,
            upcoming_interviews=upcoming_interviews,
            chart_data=chart_data,
        )

    # ------------------------------------------------------------------
    # Job Applications CRUD & Search/Filter Routes
    # ------------------------------------------------------------------

    @app.route("/jobs")
    @login_required
    def jobs_list():
        db = get_db()
        user_id = g.user["id"]

        search_query = (request.args.get("q") or "").strip()
        status_filter = (request.args.get("status") or "All").strip()
        sort_by = (request.args.get("sort") or "newest").strip()

        if status_filter != "All" and status_filter not in VALID_STATUSES:
            status_filter = "All"

        order_clauses = {
            "newest": "application_date DESC, id DESC",
            "oldest": "application_date ASC, id ASC",
            "company": "company_name COLLATE NOCASE ASC, id DESC",
            "interview": "CASE WHEN interview_date IS NULL OR TRIM(interview_date) = '' THEN 1 ELSE 0 END, interview_date ASC",
        }
        order_sql = order_clauses.get(sort_by, order_clauses["newest"])
        if sort_by not in order_clauses:
            sort_by = "newest"

        conditions = ["user_id = ?"]
        params: list[Any] = [user_id]

        if search_query:
            conditions.append("(company_name LIKE ? OR job_role LIKE ?)")
            like_term = f"%{search_query}%"
            params.extend([like_term, like_term])

        if status_filter != "All":
            conditions.append("status = ?")
            params.append(status_filter)

        where_sql = " AND ".join(conditions)
        jobs = db.execute(
            f"SELECT * FROM job_applications WHERE {where_sql} ORDER BY {order_sql}",
            params,
        ).fetchall()

        status_counts_rows = db.execute(
            "SELECT status, COUNT(*) AS count FROM job_applications WHERE user_id = ? GROUP BY status",
            (user_id,),
        ).fetchall()
        status_counts = {s: 0 for s in VALID_STATUSES}
        for row in status_counts_rows:
            if row["status"] in status_counts:
                status_counts[row["status"]] = row["count"]
        total_count = sum(status_counts.values())

        return render_template(
            "jobs.html",
            jobs=jobs,
            search_query=search_query,
            status_filter=status_filter,
            sort_by=sort_by,
            status_counts=status_counts,
            total_count=total_count,
        )

    @app.route("/jobs/add", methods=("GET", "POST"))
    @login_required
    def add_job():
        form_data = {
            "company_name": "",
            "job_role": "",
            "location": "",
            "salary": "",
            "application_date": date.today().isoformat(),
            "interview_date": "",
            "status": "Applied",
            "job_description": "",
        }
        errors: dict[str, str] = {}

        if request.method == "POST":
            cleaned, errors = _validate_job_form(request.form)
            form_data = {**cleaned, "interview_date": cleaned["interview_date"] or ""}

            if not errors:
                db = get_db()
                db.execute(
                    """
                    INSERT INTO job_applications (
                        user_id, company_name, job_role, location, salary,
                        application_date, interview_date, status, job_description
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        g.user["id"],
                        cleaned["company_name"],
                        cleaned["job_role"],
                        cleaned["location"],
                        cleaned["salary"],
                        cleaned["application_date"],
                        cleaned["interview_date"],
                        cleaned["status"],
                        cleaned["job_description"],
                    ),
                )
                db.commit()
                flash(
                    f"Added application for {cleaned['job_role']} at {cleaned['company_name']}.",
                    "success",
                )
                return redirect(url_for("jobs_list"))

        return render_template(
            "job_form.html",
            mode="add",
            form_data=form_data,
            errors=errors,
            job=None,
        )

    @app.route("/jobs/<int:job_id>")
    @login_required
    def job_detail(job_id: int):
        job = get_user_job_or_404(job_id)
        countdown_label, countdown_tone = _interview_countdown(job["interview_date"])
        return render_template(
            "job_detail.html",
            job=job,
            countdown_label=countdown_label,
            countdown_tone=countdown_tone,
        )

    @app.route("/jobs/<int:job_id>/edit", methods=("GET", "POST"))
    @login_required
    def edit_job(job_id: int):
        job = get_user_job_or_404(job_id)
        form_data = {
            "company_name": job["company_name"],
            "job_role": job["job_role"],
            "location": job["location"],
            "salary": job["salary"],
            "application_date": job["application_date"],
            "interview_date": job["interview_date"] or "",
            "status": job["status"],
            "job_description": job["job_description"],
        }
        errors: dict[str, str] = {}

        if request.method == "POST":
            cleaned, errors = _validate_job_form(request.form)
            form_data = {**cleaned, "interview_date": cleaned["interview_date"] or ""}

            if not errors:
                db = get_db()
                db.execute(
                    """
                    UPDATE job_applications
                    SET company_name = ?,
                        job_role = ?,
                        location = ?,
                        salary = ?,
                        application_date = ?,
                        interview_date = ?,
                        status = ?,
                        job_description = ?,
                        updated_at = datetime('now')
                    WHERE id = ? AND user_id = ?
                    """,
                    (
                        cleaned["company_name"],
                        cleaned["job_role"],
                        cleaned["location"],
                        cleaned["salary"],
                        cleaned["application_date"],
                        cleaned["interview_date"],
                        cleaned["status"],
                        cleaned["job_description"],
                        job_id,
                        g.user["id"],
                    ),
                )
                db.commit()
                flash(
                    f"Updated application for {cleaned['job_role']} at {cleaned['company_name']}.",
                    "success",
                )
                return redirect(url_for("job_detail", job_id=job_id))

        return render_template(
            "job_form.html",
            mode="edit",
            form_data=form_data,
            errors=errors,
            job=job,
        )

    @app.route("/jobs/<int:job_id>/status", methods=("POST",))
    @login_required
    def update_job_status(job_id: int):
        job = get_user_job_or_404(job_id)
        payload = request.get_json(silent=True) if request.is_json else request.form
        new_status = ((payload or {}).get("status") or "").strip()

        if new_status not in VALID_STATUSES:
            if request.is_json:
                return jsonify({"ok": False, "error": "Invalid status value."}), 400
            flash("Invalid application status selected.", "error")
            return redirect(url_for("jobs_list"))

        db = get_db()
        db.execute(
            """
            UPDATE job_applications
            SET status = ?, updated_at = datetime('now')
            WHERE id = ? AND user_id = ?
            """,
            (new_status, job_id, g.user["id"]),
        )
        db.commit()

        if request.is_json:
            return jsonify({"ok": True, "status": new_status, "job_id": job_id})

        flash(f"Updated status for {job['company_name']} to {new_status}.", "success")
        next_url = request.form.get("next")
        if _is_safe_redirect(next_url):
            return redirect(next_url)
        return redirect(url_for("jobs_list"))

    @app.route("/jobs/<int:job_id>/delete", methods=("POST",))
    @login_required
    def delete_job(job_id: int):
        job = get_user_job_or_404(job_id)
        db = get_db()
        db.execute(
            "DELETE FROM job_applications WHERE id = ? AND user_id = ?",
            (job_id, g.user["id"]),
        )
        db.commit()
        flash(
            f"Deleted application for {job['job_role']} at {job['company_name']}.",
            "info",
        )
        return redirect(url_for("jobs_list"))

    # ------------------------------------------------------------------
    # Interview Schedule Route
    # ------------------------------------------------------------------

    @app.route("/interviews")
    @login_required
    def interviews():
        db = get_db()
        today_str = date.today().isoformat()

        rows = db.execute(
            """
            SELECT * FROM job_applications
            WHERE user_id = ?
              AND interview_date IS NOT NULL
              AND TRIM(interview_date) != ''
            ORDER BY interview_date ASC, id ASC
            """,
            (g.user["id"],),
        ).fetchall()

        upcoming: list[dict[str, Any]] = []
        past: list[dict[str, Any]] = []

        for row in rows:
            item = dict(row)
            label, tone = _interview_countdown(row["interview_date"])
            item["countdown_label"] = label
            item["countdown_tone"] = tone
            if row["interview_date"] >= today_str:
                upcoming.append(item)
            else:
                past.append(item)

        past.reverse()

        return render_template(
            "interviews.html",
            upcoming_interviews=upcoming,
            past_interviews=past,
        )

    # ------------------------------------------------------------------
    # Health Check & Error Handlers
    # ------------------------------------------------------------------

    @app.route("/healthz")
    def healthz():
        get_db().execute("SELECT 1").fetchone()
        return jsonify({"status": "ok"}), 200

    @app.errorhandler(403)
    def forbidden(error):
        return (
            render_template(
                "error.html",
                code=403,
                title="Access Denied",
                message="Your request could not be verified or you do not have permission to access this resource.",
            ),
            403,
        )

    @app.errorhandler(404)
    def not_found(error):
        return (
            render_template(
                "error.html",
                code=404,
                title="Page Not Found",
                message="The page or job application you requested does not exist.",
            ),
            404,
        )

    @app.errorhandler(500)
    def internal_error(error):
        return (
            render_template(
                "error.html",
                code=500,
                title="Something Went Wrong",
                message="An unexpected server error occurred. Please try again in a moment.",
            ),
            500,
        )

    return app


app = create_app()

if __name__ == "__main__":
    is_prod = _is_production()
    port = int(os.environ.get("PORT", "5000"))
    default_host = "0.0.0.0" if (is_prod or "PORT" in os.environ) else "127.0.0.1"
    host = os.environ.get("HOST", default_host)
    debug_mode = False if is_prod else os.environ.get("FLASK_DEBUG", "1").strip().lower() in ("1", "true", "yes")
    app.run(debug=debug_mode, host=host, port=port)
