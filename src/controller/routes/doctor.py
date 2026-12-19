"""Doctor workspace: schedule and profile management (FR-07, FR-22, FR-23)."""
from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from pydantic import ValidationError

from src.controller.routes.auth import role_required
from src.model.schemas import DoctorProfileSchema, ScheduleSchema, error_message, UpdateCarePlanSchema
from src.model.services import (get_doctor_workspace_data,
                            update_doctor_profile, update_doctor_schedule,doctor_reject_care_plan,doctor_update_care_plan)
from src.controller.auth_utils import first_error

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
@doctor_bp.route("/doctor/care-plans/<int:plan_id>/edit", methods=["POST"])
@role_required("doctor")
def edit_care_plan(plan_id):
    try:
        data = UpdateCarePlanSchema(**request.form.to_dict())
        doctor_update_care_plan(plan_id, session["user_id"], data.title,
                                data.appointment_dates, data.notes)
    except ValidationError as err:
        flash(first_error(err), "danger")
    except ValueError as err:
        flash(str(err), "danger")
    else:
        flash("Care plan updated and approved.", "success")
    return redirect(url_for("doctor.dashboard"))


@doctor_bp.route("/doctor/care-plans/<int:plan_id>/reject", methods=["POST"])
@role_required("doctor")
def reject_care_plan(plan_id):
    try:
        doctor_reject_care_plan(plan_id, session["user_id"], request.form.get("reason"))
    except ValueError as err:
        flash(str(err), "danger")
    else:
        flash("Care plan rejected.", "warning")
    return redirect(url_for("doctor.dashboard"))