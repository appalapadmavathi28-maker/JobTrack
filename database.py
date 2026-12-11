"""Database setup and connection helpers for JobTrack."""

import os
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR / "instance" / "jobtrack.db"
RENDER_DATA_DIR = Path("/var/data")


def get_db_path() -> Path:
    """Return the configured SQLite database path.

    Precedence:
    1. JOBTRACK_DB_PATH environment variable (if set).
    2. /var/data/jobtrack.db when running on Render with a persistent disk mounted.
    3. Local default at <project>/instance/jobtrack.db.
    """
    env_path = (os.environ.get("JOBTRACK_DB_PATH") or "").strip()
    if env_path:
        candidate = Path(env_path)
        if env_path.endswith(("/", "\\")) or candidate.is_dir():
            return candidate / "jobtrack.db"
        return candidate

    if os.environ.get("RENDER", "").lower() in ("1", "true", "yes") and RENDER_DATA_DIR.is_dir():
        return RENDER_DATA_DIR / "jobtrack.db"

    return DEFAULT_DB_PATH


def get_db_connection(db_path: Path | str | None = None) -> sqlite3.Connection:
    """Open a SQLite connection with row factory, timeout, and foreign keys enabled."""
    target_path = Path(db_path) if db_path else get_db_path()
    target_path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(target_path), timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 5000;")
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: Path | str | None = None) -> None:
    """Create database tables and indexes if they do not already exist."""
    conn = get_db_connection(db_path)
    try:
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS job_applications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                company_name TEXT NOT NULL,
                job_role TEXT NOT NULL,
                location TEXT NOT NULL DEFAULT '',
                salary TEXT NOT NULL DEFAULT '',
                application_date TEXT NOT NULL,
                interview_date TEXT DEFAULT NULL,
                status TEXT NOT NULL DEFAULT 'Applied'
                    CHECK (status IN ('Applied', 'Interview', 'Selected', 'Rejected')),
                job_description TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now')),
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_jobs_user_id
                ON job_applications (user_id);

            CREATE INDEX IF NOT EXISTS idx_jobs_user_status
                ON job_applications (user_id, status);

            CREATE INDEX IF NOT EXISTS idx_jobs_user_interview
                ON job_applications (user_id, interview_date);
            """
        )
        conn.commit()
    finally:
        conn.close()
