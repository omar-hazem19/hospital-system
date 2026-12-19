"""Flask application factory: wires config, database, blueprints and app-wide handlers."""
import sys
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from flask import Flask, flash, redirect, request, session, url_for

from src.config import CONFIG_MAP
from src.controller.routes.admin import admin_bp
from src.controller.routes.appointment import appointment_bp
from src.controller.routes.auth import auth_bp
from src.controller.routes.clinical import clinical_bp
from src.controller.routes.doctor import doctor_bp
from src.controller.routes.main import main_bp
from src.controller.routes.patient import patient_bp
from src.model.database import db, init_db, seed_data


def create_app(config_name="development"):
    app = Flask(__name__, template_folder="view/templates", static_folder="view/static")

    config_class = CONFIG_MAP[config_name]
    app.config.from_object(config_class)
    if hasattr(config_class, "init_app"):
        config_class.init_app(app)  # e.g. production requires SECRET_KEY

    # init_db() is the project's single DB setup: db.init_app(app) + create_all().
    init_db(app)

    for blueprint in (main_bp, auth_bp, patient_bp, doctor_bp,
                      appointment_bp, clinical_bp, admin_bp):
        app.register_blueprint(blueprint)

    # Application-wide behaviour (not the job of any single blueprint).
    @app.errorhandler(404)
    def not_found(_error):
        if request.path == "/favicon.ico":
            return "", 204
        flash("Sorry, that page does not exist.", "warning")
        return redirect(url_for("main.home"))

    @app.errorhandler(500)
    def server_error(_error):
        db.session.rollback()
        flash("Something went wrong on our side. Please try again.", "danger")
        return redirect(url_for("main.home"))

    @app.before_request
    def check_session_inactivity():
        if request.endpoint == "static":
            return

        if "user_id" in session:
            now = datetime.utcnow().timestamp()
            last_activity = session.get("last_activity", now)
            timeout_seconds = app.config["SESSION_TIMEOUT_MINUTES"] * 60

            if now - last_activity > timeout_seconds:
                session.clear()
                flash("Your session expired due to inactivity. Please sign in again.", "warning")
                return redirect(url_for("auth.login"))

            session["last_activity"] = now

    # Insert demo accounts (only if the database is empty).
    with app.app_context():
        seed_data()

    return app


if __name__ == "__main__":
    create_app("development").run()
