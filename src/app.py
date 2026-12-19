"""Flask entry point: wires config, database, blueprints and public pages."""
import sys
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from flask import Flask, flash, redirect, render_template, request, session, url_for

from src.config import Config
from src.controller.routes.admin import admin_bp
from src.controller.routes.appointment import appointment_bp
from src.controller.routes.auth import auth_bp
from src.controller.routes.clinical import clinical_bp
from src.controller.routes.doctor import doctor_bp
from src.controller.routes.patient import patient_bp
from src.model.database import db, init_db, seed_data

app = Flask(__name__, template_folder="view/templates", static_folder="view/static")
app.config.from_object(Config)

# Create tables, then insert demo accounts (only if the database is empty).
init_db(app)
with app.app_context():
    seed_data()

for blueprint in (auth_bp, patient_bp, doctor_bp, appointment_bp, clinical_bp, admin_bp):
    app.register_blueprint(blueprint)

app = Flask(__name__, template_folder="view/templates", static_folder="view/static")
app.config.from_object(Config)

# Create tables, then insert demo accounts (only if the database is empty).
init_db(app)
with app.app_context():
    seed_data()

for blueprint in (auth_bp, patient_bp, doctor_bp, appointment_bp, clinical_bp, admin_bp):
    app.register_blueprint(blueprint)


# Public pages
@app.route("/")
def home():
    return render_template("home.html")


@app.route("/about")
@app.route("/help")
def about_help():
    return render_template("about_help.html")


# Safe error pages 
@app.errorhandler(404)
def not_found(_error):
    if request.path == "/favicon.ico":
        return "", 204
    flash("Sorry, that page does not exist.", "warning")
    return redirect(url_for("home"))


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


@app.errorhandler(500)
def server_error(_error):
    db.session.rollback()
    flash("Something went wrong on our side. Please try again.", "danger")
    return redirect(url_for("home"))


if __name__ == "__main__":
    app.run(debug=True)
