"""Automated test suite for JobTrack."""

from __future__ import annotations

import re
from datetime import date, timedelta
from pathlib import Path

import pytest

from app import create_app
from database import get_db_connection


@pytest.fixture()
def app(tmp_path: Path):
    db_file = tmp_path / "test_jobtrack.db"
    test_app = create_app(
        {
            "TESTING": True,
            "DATABASE": str(db_file),
            "SECRET_KEY": "test-secret-key",
            "CSRF_ENABLED": True,
        }
    )
    yield test_app


@pytest.fixture()
def client(app):
    return app.test_client()


def extract_csrf_token(html: str) -> str:
    match = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
    assert match is not None, "CSRF token not found in HTML response"
    return match.group(1)


def register_user(client, full_name="Alice Coder", email="alice@example.com", password="password123"):
    page = client.get("/register")
    token = extract_csrf_token(page.get_data(as_text=True))
    return client.post(
        "/register",
        data={
            "csrf_token": token,
            "full_name": full_name,
            "email": email,
            "password": password,
            "confirm_password": password,
        },
        follow_redirects=True,
    )


def login_user(client, email="alice@example.com", password="password123"):
    page = client.get("/login")
    token = extract_csrf_token(page.get_data(as_text=True))
    return client.post(
        "/login",
        data={
            "csrf_token": token,
            "email": email,
            "password": password,
        },
        follow_redirects=True,
    )


def add_job_via_form(
    client,
    company_name="Acme Corp",
    job_role="Python Engineer",
    location="Remote",
    salary="$110,000",
    application_date=None,
    interview_date="",
    status="Applied",
    job_description="Build Flask APIs and SQLite pipelines.",
):
    page = client.get("/jobs/add")
    token = extract_csrf_token(page.get_data(as_text=True))
    return client.post(
        "/jobs/add",
        data={
            "csrf_token": token,
            "company_name": company_name,
            "job_role": job_role,
            "location": location,
            "salary": salary,
            "application_date": application_date or date.today().isoformat(),
            "interview_date": interview_date,
            "status": status,
            "job_description": job_description,
        },
        follow_redirects=True,
    )


# ------------------------------------------------------------------
# Authentication Tests
# ------------------------------------------------------------------


def test_unauthenticated_redirect(client):
    res = client.get("/dashboard", follow_redirects=False)
    assert res.status_code == 302
    assert "/login" in res.headers["Location"]


def test_registration_hashes_password_and_logs_in(app, client):
    res = register_user(client)
    assert res.status_code == 200
    assert b"Welcome to JobTrack, Alice Coder!" in res.data

    conn = get_db_connection(app.config["DATABASE"])
    row = conn.execute("SELECT * FROM users WHERE email = ?", ("alice@example.com",)).fetchone()
    conn.close()

    assert row is not None
    assert row["password_hash"] != "password123"
    assert row["password_hash"].startswith(("scrypt:", "pbkdf2:"))


def test_register_validation_errors(client):
    page = client.get("/register")
    token = extract_csrf_token(page.get_data(as_text=True))
    res = client.post(
        "/register",
        data={
            "csrf_token": token,
            "full_name": "A",
            "email": "not-an-email",
            "password": "123",
            "confirm_password": "456",
        },
    )
    body = res.get_data(as_text=True)
    assert "Full name must be between 2 and 80 characters." in body
    assert "Please enter a valid email address." in body
    assert "Password must be at least 6 characters long." in body
    assert "Passwords do not match." in body


def test_duplicate_email_rejected(client):
    register_user(client, email="dup@example.com")
    # Logout first
    dash = client.get("/dashboard")
    token = extract_csrf_token(dash.get_data(as_text=True))
    client.post("/logout", data={"csrf_token": token}, follow_redirects=True)

    res = register_user(client, full_name="Bob", email="DUP@example.com")
    assert b"An account with this email already exists." in res.data


def test_login_invalid_and_valid_and_logout(client):
    register_user(client, email="user@example.com", password="secret99")
    dash = client.get("/dashboard")
    token = extract_csrf_token(dash.get_data(as_text=True))
    logout_res = client.post("/logout", data={"csrf_token": token}, follow_redirects=True)
    assert b"You have been logged out securely." in logout_res.data

    bad_res = login_user(client, email="user@example.com", password="wrongpassword")
    assert b"Invalid email or password" in bad_res.data

    good_res = login_user(client, email="user@example.com", password="secret99")
    assert b"Welcome back, Alice Coder!" in good_res.data


def test_csrf_protection_blocks_missing_token(client):
    register_user(client)
    res = client.post("/jobs/add", data={"company_name": "Test", "job_role": "Dev"})
    assert res.status_code == 403


# ------------------------------------------------------------------
# Job CRUD, Validation & Authorization Tests
# ------------------------------------------------------------------


def test_add_view_edit_delete_job(app, client):
    register_user(client)

    today = date.today().isoformat()
    tomorrow = (date.today() + timedelta(days=1)).isoformat()

    add_res = add_job_via_form(
        client,
        company_name="Stripe",
        job_role="Backend Engineer",
        location="San Francisco, CA",
        salary="$145,000",
        application_date=today,
        interview_date=tomorrow,
        status="Interview",
        job_description="Payments infrastructure role.",
    )
    assert add_res.status_code == 200
    assert b"Stripe" in add_res.data
    assert b"Backend Engineer" in add_res.data

    conn = get_db_connection(app.config["DATABASE"])
    job = conn.execute("SELECT * FROM job_applications WHERE company_name = 'Stripe'").fetchone()
    conn.close()
    assert job is not None
    job_id = job["id"]

    # Detail view
    detail_res = client.get(f"/jobs/{job_id}")
    assert detail_res.status_code == 200
    assert b"Payments infrastructure role." in detail_res.data
    assert b"Tomorrow" in detail_res.data

    # Edit job
    edit_page = client.get(f"/jobs/{job_id}/edit")
    token = extract_csrf_token(edit_page.get_data(as_text=True))
    edit_res = client.post(
        f"/jobs/{job_id}/edit",
        data={
            "csrf_token": token,
            "company_name": "Stripe Inc.",
            "job_role": "Senior Backend Engineer",
            "location": "Remote",
            "salary": "$165,000",
            "application_date": today,
            "interview_date": tomorrow,
            "status": "Selected",
            "job_description": "Offer received!",
        },
        follow_redirects=True,
    )
    assert edit_res.status_code == 200
    assert b"Stripe Inc." in edit_res.data
    assert b"Offer received!" in edit_res.data

    # Delete job
    detail_after = client.get(f"/jobs/{job_id}")
    del_token = extract_csrf_token(detail_after.get_data(as_text=True))
    del_res = client.post(f"/jobs/{job_id}/delete", data={"csrf_token": del_token}, follow_redirects=True)
    assert del_res.status_code == 200
    assert b"Deleted application for Senior Backend Engineer at Stripe Inc." in del_res.data
    assert client.get(f"/jobs/{job_id}").status_code == 404


def test_job_form_validation_rejects_bad_inputs(client):
    register_user(client)
    today = date.today()
    yesterday = (today - timedelta(days=1)).isoformat()

    res = add_job_via_form(
        client,
        company_name="",
        job_role="",
        application_date=today.isoformat(),
        interview_date=yesterday,
        status="InvalidStatus",
    )
    body = res.get_data(as_text=True)
    assert "Company name is required." in body
    assert "Job role is required." in body
    assert "Interview date cannot be earlier than the application date." in body
    assert "Please choose a valid application status." in body


def test_user_cannot_access_other_users_jobs(app, client):
    register_user(client, full_name="Alice", email="alice@example.com")
    add_job_via_form(client, company_name="PrivateCo", job_role="Security Lead")

    conn = get_db_connection(app.config["DATABASE"])
    job_id = conn.execute("SELECT id FROM job_applications WHERE company_name = 'PrivateCo'").fetchone()["id"]
    conn.close()

    # Logout Alice and register Bob
    dash = client.get("/dashboard")
    token = extract_csrf_token(dash.get_data(as_text=True))
    client.post("/logout", data={"csrf_token": token})

    register_user(client, full_name="Bob", email="bob@example.com")
    assert client.get(f"/jobs/{job_id}").status_code == 404
    assert client.get(f"/jobs/{job_id}/edit").status_code == 404

    bob_dash = client.get("/dashboard")
    bob_token = extract_csrf_token(bob_dash.get_data(as_text=True))
    assert client.post(f"/jobs/{job_id}/delete", data={"csrf_token": bob_token}).status_code == 404


# ------------------------------------------------------------------
# Dashboard, Search, Filter, Quick Status & Interview Schedule Tests
# ------------------------------------------------------------------


def test_dashboard_counts_search_filter_and_interviews(app, client):
    register_user(client)
    today = date.today()
    future_date = (today + timedelta(days=4)).isoformat()
    past_date = (today - timedelta(days=5)).isoformat()
    earlier_app = (today - timedelta(days=10)).isoformat()

    add_job_via_form(client, company_name="AlphaTech", job_role="Frontend Dev", status="Applied")
    add_job_via_form(
        client,
        company_name="BetaCloud",
        job_role="Backend Dev",
        status="Interview",
        application_date=today.isoformat(),
        interview_date=future_date,
    )
    add_job_via_form(
        client,
        company_name="GammaAI",
        job_role="ML Engineer",
        status="Selected",
        application_date=earlier_app,
        interview_date=past_date,
    )
    add_job_via_form(client, company_name="DeltaSoft", job_role="QA Analyst", status="Rejected")

    # Dashboard renders all counts and recent applications
    dash = client.get("/dashboard")
    dash_html = dash.get_data(as_text=True)
    assert dash.status_code == 200
    assert "AlphaTech" in dash_html
    assert "BetaCloud" in dash_html
    assert "In 4 days" in dash_html

    # Search by company & role
    search_company = client.get("/jobs?q=BetaCloud").get_data(as_text=True)
    assert "BetaCloud" in search_company
    assert "AlphaTech" not in search_company

    search_role = client.get("/jobs?q=ML+Engineer").get_data(as_text=True)
    assert "GammaAI" in search_role
    assert "DeltaSoft" not in search_role

    # Filter by status
    filtered = client.get("/jobs?status=Selected").get_data(as_text=True)
    assert "GammaAI" in filtered
    assert "AlphaTech" not in filtered

    # AJAX quick status update
    conn = get_db_connection(app.config["DATABASE"])
    alpha_id = conn.execute("SELECT id FROM job_applications WHERE company_name = 'AlphaTech'").fetchone()["id"]
    conn.close()

    jobs_page = client.get("/jobs").get_data(as_text=True)
    token = extract_csrf_token(jobs_page)
    ajax_res = client.post(
        f"/jobs/{alpha_id}/status",
        json={"status": "Interview"},
        headers={"X-CSRFToken": token, "X-Requested-With": "XMLHttpRequest"},
    )
    assert ajax_res.status_code == 200
    assert ajax_res.get_json()["status"] == "Interview"

    # Interview schedule separates upcoming and past
    interviews_html = client.get("/interviews").get_data(as_text=True)
    assert "BetaCloud" in interviews_html
    assert "GammaAI" in interviews_html
    assert "In 4 days" in interviews_html
    assert "5 days ago" in interviews_html


# ------------------------------------------------------------------
# Production / Render Configuration & Health Check Tests
# ------------------------------------------------------------------


def test_healthz_and_security_headers(client):
    res = client.get("/healthz")
    assert res.status_code == 200
    assert res.get_json() == {"status": "ok"}
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "SAMEORIGIN"
    assert res.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"


def test_env_db_path_and_production_config(monkeypatch, tmp_path: Path):
    from database import get_db_path

    # Explicit file path
    custom_db = tmp_path / "var_data" / "jobtrack.db"
    monkeypatch.setenv("JOBTRACK_DB_PATH", str(custom_db))
    assert get_db_path() == custom_db

    # Directory path resolves to <dir>/jobtrack.db
    dir_only = tmp_path / "disk_mount"
    dir_only.mkdir()
    monkeypatch.setenv("JOBTRACK_DB_PATH", str(dir_only))
    assert get_db_path() == dir_only / "jobtrack.db"

    # Production mode uses JOBTRACK_SECRET_KEY and secure cookies
    monkeypatch.setenv("JOBTRACK_DB_PATH", str(custom_db))
    monkeypatch.setenv("JOBTRACK_SECRET_KEY", "prod-render-secret-value")
    monkeypatch.setenv("RENDER", "true")

    prod_app = create_app()
    assert prod_app.config["SECRET_KEY"] == "prod-render-secret-value"
    assert prod_app.config["DATABASE"] == str(custom_db)
    assert prod_app.config["SESSION_COOKIE_SECURE"] is True
    assert prod_app.config["PREFERRED_URL_SCHEME"] == "https"
    assert custom_db.exists()

    # Local dev keeps SESSION_COOKIE_SECURE=False
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.delenv("FLASK_ENV", raising=False)
    local_app = create_app({"DATABASE": str(tmp_path / "local.db")})
    assert local_app.config["SESSION_COOKIE_SECURE"] is False
    assert local_app.config["PREFERRED_URL_SCHEME"] == "http"
