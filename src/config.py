"""Application configuration.

Values come from a local ``.env`` file (see ``.env.example``) so that
passwords and secrets are never committed to Git.
"""
import os
from datetime import timedelta
from urllib.parse import quote_plus

from dotenv import load_dotenv

load_dotenv()  # reads .env from the project root (current working directory)


def _build_mysql_uri() -> str:
    """Build the SQLAlchemy URI for MySQL via PyMySQL."""
    user = quote_plus(os.getenv("MYSQL_USER") or "root")
    # quote_plus makes passwords containing characters such as @ or / safe
    password = quote_plus(os.getenv("MYSQL_PASSWORD", ""))
    host = os.getenv("MYSQL_HOST") or "127.0.0.1"
    port = os.getenv("MYSQL_PORT") or "3306"
    db_name = os.getenv("MYSQL_DB") or "clinic_portal"
    return f"mysql+pymysql://{user}:{password}@{host}:{port}/{db_name}?charset=utf8mb4"


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY") or "dev-only-change-me"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_DATABASE_URI = os.getenv("SQLALCHEMY_DATABASE_URI") or _build_mysql_uri()
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}
    
    # automatic session inactivity timeout
    SESSION_TIMEOUT_MINUTES = int(os.getenv("SESSION_TIMEOUT_MINUTES", 15))
    PERMANENT_SESSION_TIMEOUT = timedelta(minutes=SESSION_TIMEOUT_MINUTES)
