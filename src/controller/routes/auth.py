"""Registration, login, logout and the role-based access decorators."""
from functools import wraps
from datetime import datetime

from flask import (Blueprint, flash, redirect, render_template, request,
                   session, url_for)
from pydantic import ValidationError

from src.model.schemas import RegisterSchema, error_message
from src.model.services import authenticate_user, get_user, register_patient

auth_bp = Blueprint("auth", __name__)

# Where each role lands after login (and after actions like cancelling).
ROLE_HOME = {
    "patient": "patient.dashboard",
    "doctor": "doctor.dashboard",
    "front_desk": "appointment.frontdesk_book",
    "admin": "admin.dashboard",
}


def home_for_role(role):
    return url_for(ROLE_HOME.get(role, "main.home"))


def _session_account_is_active():
    """FR-14: re-check the account on every protected request. A deactivated
    user is signed out straight away, and role changes apply immediately."""
    user = get_user(session.get("user_id"))
    if user is None or user.status != "active":
        session.clear()
        flash("Your account is deactivated. Contact clinic admin.", "danger")
        return False
    session["role"] = user.role
    return True


def login_required(view):
    """Redirect to the login page if nobody is signed in."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please sign in to continue.", "warning")
            return redirect(url_for("auth.login"))
        if not _session_account_is_active():
            return redirect(url_for("auth.login"))
        return view(*args, **kwargs)
    return wrapped


def role_required(*roles):
    """Allow only the listed roles (also implies being signed in and active)."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not session.get("user_id"):
                flash("Please sign in to continue.", "warning")
                return redirect(url_for("auth.login"))
            if not _session_account_is_active():
                return redirect(url_for("auth.login"))
            if session.get("role") not in roles:
                flash("You do not have permission to open that page.", "danger")
                return redirect(home_for_role(session.get("role")))
            return view(*args, **kwargs)
        return wrapped
    return decorator


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        try:
            data = RegisterSchema(
                name=request.form.get("name"),
                email=request.form.get("email"),
                password=request.form.get("password"),
            )
            register_patient(data.name, data.email, data.password)
            flash("Account created. You can now sign in.", "success")
            return redirect(url_for("auth.login"))
        except (ValidationError, ValueError) as e:
            flash(error_message(e), "danger")
    return render_template("register.html")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        try:
            user = authenticate_user(request.form.get("email"), request.form.get("password"))
        except ValueError as e:  # e.g. "Account is deactivated. Contact clinic admin."
            flash(str(e), "danger")
        else:
            if user is None:
                flash("Incorrect email or password.", "danger")
            else:
                session.clear()  # start a fresh session on every login
                session["user_id"] = user.user_id
                session["role"] = user.role
                session["email"] = user.email
                session["last_activity"] = datetime.utcnow().timestamp()
                return redirect(home_for_role(user.role))  # admin -> /admin/dashboard
    return render_template("login.html")


@auth_bp.route("/logout")
def logout():
    session.clear()
    flash("You have been signed out.", "info")
    return redirect(url_for("main.home"))
