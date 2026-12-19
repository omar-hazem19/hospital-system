"""Application configuration.

Values come from a local ``.env`` file (see ``.env.example``) so that
passwords and secrets are never committed to Git.
"""
import os
from datetime import timedelta
from urllib.parse import quote_plus, urlparse

from dotenv import load_dotenv

load_dotenv()  # reads .env from the project root (current working directory)


def _build_mysql_uri(db_name: str | None = None) -> str:
    """Build the SQLAlchemy URI for MySQL via PyMySQL."""
    user = quote_plus(os.getenv("MYSQL_USER") or "root")
    # quote_plus makes passwords containing characters such as @ or / safe
    password = quote_plus(os.getenv("MYSQL_PASSWORD", ""))
    host = os.getenv("MYSQL_HOST") or "127.0.0.1"
    port = os.getenv("MYSQL_PORT") or "3306"
    db_name = db_name or os.getenv("MYSQL_DB") or "clinic_portal"
    return f"mysql+pymysql://{user}:{password}@{host}:{port}/{db_name}?charset=utf8mb4"


def _build_test_uri() -> str:
    """URI of the dedicated test database (always a ``*_test`` database)."""
    explicit = os.getenv("TEST_DATABASE_URI")
    if explicit:
        return explicit
    base_db = os.getenv("MYSQL_DB") or "clinic_portal"
    test_db = base_db if base_db.endswith("_test") else f"{base_db}_test"
    return _build_mysql_uri(test_db)


class Config:
    """Settings shared by every environment."""
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    SESSION_TIMEOUT_MINUTES = int(os.getenv("SESSION_TIMEOUT_MINUTES", 15))
    PERMANENT_SESSION_LIFETIME = timedelta(minutes=SESSION_TIMEOUT_MINUTES)

    DEBUG = False
    TESTING = False


class DevelopmentConfig(Config):
    DEBUG = True
    SECRET_KEY = os.getenv("SECRET_KEY") or "dev-only-change-me"
    SQLALCHEMY_DATABASE_URI = os.getenv("SQLALCHEMY_DATABASE_URI") or _build_mysql_uri()


class TestingConfig(Config):
    TESTING = True
    WTF_CSRF_ENABLED = False
    SECRET_KEY = "test-only-secret"
    # Never reads SQLALCHEMY_DATABASE_URI, so it cannot pick up the dev database.
    SQLALCHEMY_DATABASE_URI = _build_test_uri()

    @classmethod
    def init_app(cls, app):
        """Refuse to run the tests against anything but a *_test database."""
        db_name = urlparse(app.config["SQLALCHEMY_DATABASE_URI"]).path.lstrip("/")
        if not db_name.endswith("_test"):
            raise RuntimeError(f"Refusing to run tests against non-test DB '{db_name}'.")


class ProductionConfig(Config):
    DEBUG = False
    SQLALCHEMY_DATABASE_URI = os.getenv("SQLALCHEMY_DATABASE_URI") or _build_mysql_uri()

    @classmethod
    def init_app(cls, app):
        """No fallback secret: production must be started with SECRET_KEY set."""
        secret = os.getenv("SECRET_KEY")
        if not secret:
            raise RuntimeError("SECRET_KEY environment variable is required in production.")
        app.config["SECRET_KEY"] = secret


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}
