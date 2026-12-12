"""Admin area: audit logs, user & role management, master schedule (FR-13, FR-14, FR-15)."""
from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from pydantic import ValidationError

from src.controller.routes.auth import home_for_role, role_required
from src.model.schemas import (AdminCreateUserSchema, AdminScheduleOverrideSchema,
                               AdminUpdateUserSchema, error_message)
from src.model.services import (AUDIT_ACTIONS, ROLES, USER_STATUSES,
                                admin_cancel_conflicting_appointment,
                                admin_create_user, admin_override_schedule,
                                admin_update_user, get_all_users, get_audit_logs,
                                get_master_schedule_data)

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


def _back(tab):
    """Admins return to their dashboard tab; front desk (who can only POST
    schedule actions) returns to their own home page."""
    if session.get("role") == "admin":
        return redirect(url_for("admin.dashboard", _anchor=tab))
    return redirect(home_for_role(session.get("role")))


@admin_bp.route("/dashboard")
@role_required("admin")
def dashboard():
    action = (request.args.get("action") or "").strip().upper()
    selected_action = action if action in AUDIT_ACTIONS else ""
    master = get_master_schedule_data()
    return render_template("admin_dashboard.html",
                           users=get_all_users(),
                           doctors=master["doctors"],
                           appointments=master["appointments"],
                           conflicts=master["conflicts"],
                           logs=get_audit_logs(selected_action or None),
                           selected_action=selected_action,
                           roles=ROLES, statuses=USER_STATUSES,
                           audit_actions=AUDIT_ACTIONS)


@admin_bp.route("/users/create", methods=["POST"])
@role_required("admin")
def create_user():
    try:
        data = AdminCreateUserSchema(
            name=request.form.get("name", ""),
            email=request.form.get("email", ""),
            password=request.form.get("password", ""),
            role=request.form.get("role", ""),
            specialty=request.form.get("specialty", ""),
        )
        admin_create_user(data.name, data.email, data.password, data.role, data.specialty)
        flash(f"Account created for {data.email}.", "success")
    except (ValidationError, ValueError) as e:
        flash(error_message(e), "danger")
    return _back("users")


@admin_bp.route("/users/<int:user_id>/update", methods=["POST"])
@role_required("admin")
def update_user(user_id):
    try:
        data = AdminUpdateUserSchema(role=request.form.get("role", ""),
                                     status=request.form.get("status", ""))
        admin_update_user(user_id, data.role, data.status, session["user_id"])
        flash("User updated.", "success")
    except (ValidationError, ValueError) as e:
        flash(error_message(e), "danger")
    return _back("users")


@admin_bp.route("/schedules/override", methods=["POST"])
@role_required("admin", "front_desk")
def override_schedule():
    try:
        data = AdminScheduleOverrideSchema(
            doctor_id=request.form.get("doctor_id", ""),
            working_hours=request.form.get("working_hours", ""),
            break_times=request.form.get("break_times", ""),
            unavailable_days=request.form.get("unavailable_days", ""),
        )
        admin_override_schedule(data.doctor_id, data.working_hours,
                                data.break_times, data.unavailable_days)
        flash("Doctor schedule updated.", "success")
    except (ValidationError, ValueError) as e:
        flash(error_message(e), "danger")
    return _back("schedule")


@admin_bp.route("/appointments/<int:appointment_id>/cancel", methods=["POST"])
@role_required("admin", "front_desk")
def cancel_appointment(appointment_id):
    try:
        admin_cancel_conflicting_appointment(appointment_id)
        flash("Appointment cancelled.", "success")
    except ValueError as e:
        flash(error_message(e), "danger")
    return _back("schedule")