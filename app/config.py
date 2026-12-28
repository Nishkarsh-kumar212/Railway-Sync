"""Application configuration loaded from environment variables / .env."""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

MYSQL_HOST = os.getenv("MYSQL_HOST", "127.0.0.1")
MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))
MYSQL_USER = os.getenv("MYSQL_USER", "root")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "")
MYSQL_DATABASE = os.getenv("MYSQL_DATABASE", "railsync")

APP_HOST = os.getenv("APP_HOST", "0.0.0.0")
APP_PORT = int(os.getenv("APP_PORT", "8000"))

SESSION_COOKIE_NAME = os.getenv("SESSION_COOKIE_NAME", "railsync_session")
SESSION_DURATION_HOURS = int(os.getenv("SESSION_DURATION_HOURS", "168"))  # 7 days
AUTO_INIT_DB = os.getenv("AUTO_INIT_DB", "true").lower() in ("1", "true", "yes")

SCHEMA_SQL_PATH = BASE_DIR / "sql" / "schema.sql"
SEED_SQL_PATH = BASE_DIR / "sql" / "seed.sql"
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"
