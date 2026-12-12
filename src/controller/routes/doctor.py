"""Doctor workspace: schedule and profile management (FR-07, FR-22, FR-23)."""
from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from pydantic import ValidationError

from controller.routes.auth import role_required
from model.schemas import DoctorProfileSchema, ScheduleSchema, error_message
from model.services import (get_doctor_workspace_data,
                            update_doctor_profile, update_doctor_schedule)

doctor_bp = Blueprint("doctor", __name__)


@doctor_bp.route("/doctor/dashboard")
@role_required("doctor")
def dashboard():
    try:
        data = get_doctor_workspace_data(session["user_id"])
    except ValueError as e:
        flash(error_message(e), "danger")
        session.clear()
        return redirect(url_for("auth.login"))
    return render_template("doctor_workspace.html",
                           doctor=data["doctor"], schedule=data["schedule"],
                           appointments=data["appointments"],
                           pending_requests=data["pending_requests"])


@doctor_bp.route("/doctor/schedule", methods=["POST"])
@role_required("doctor")
def update_schedule():
    try:
        data = ScheduleSchema(
            working_hours=request.form.get("working_hours"),
            break_times=request.form.get("break_times", ""),
            unavailable_days=request.form.get("unavailable_days", ""),
        )
        update_doctor_schedule(session["user_id"], data.working_hours,
                               data.break_times, data.unavailable_days)
        flash("Your schedule has been saved.", "success")
    except (ValidationError, ValueError) as e:
        flash(error_message(e), "danger")
    return redirect(url_for("doctor.dashboard"))


@doctor_bp.route("/doctor/profile", methods=["POST"])
@role_required("doctor")
def update_profile():
    try:
        data = DoctorProfileSchema( #using doctor validation schema
            name=request.form.get("name"),
            specialty=request.form.get("specialty"),
            alma_mater=request.form.get("alma_mater", ""),
            live_status=request.form.get("live_status"),
        )
        update_doctor_profile(session["user_id"], data.name, data.specialty,
                              data.alma_mater, data.live_status)
        flash("Your profile and status have been updated.", "success")
    except (ValidationError, ValueError) as e:
        flash(error_message(e), "danger")
    return redirect(url_for("doctor.dashboard"))