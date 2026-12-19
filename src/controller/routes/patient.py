"""Patient dashboard and profile update (FR-02, FR-03, FR-17)."""
from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from pydantic import ValidationError

from src.controller.routes.auth import role_required
from src.model.schemas import (
    CreateCarePlanSchema,
    FeedbackSchema,
    PatientProfileSchema,
    error_message,
)
from src.model.services import (
    create_care_plan,
    get_patient_billing_detail,
    get_patient_dashboard_data,
    submit_appointment_feedback,
    update_patient_profile,
)

patient_bp = Blueprint("patient", __name__)


@patient_bp.route("/patient/dashboard")
@role_required("patient")
def dashboard():
    try:
        data = get_patient_dashboard_data(session["user_id"])
    except ValueError as e:
        flash(error_message(e), "danger")
        session.clear()
        return redirect(url_for("auth.login"))
    return render_template(
        "patient_dashboard.html",
        patient=data["patient"],
        appointments=data["appointments"],
        records=data["records"],
        prescriptions=data["prescriptions"],
        bills=data["bills"],
        care_plans=data["care_plans"],
        doctors=data["doctors"],
    )


@patient_bp.route("/patient/profile", methods=["POST"])
@role_required("patient")
def update_profile():
    try:
        data = PatientProfileSchema(
            name=request.form.get("name"),
            emergency_contact=request.form.get("emergency_contact", ""),
            insurance_info=request.form.get("insurance_info", ""),
        )
        update_patient_profile(
            session["user_id"],
            data.name,
            data.emergency_contact,
            data.insurance_info,
        )
        flash("Your profile has been updated.", "success")
    except (ValidationError, ValueError) as e:
        flash(error_message(e), "danger")
    return redirect(url_for("patient.dashboard"))


@patient_bp.route("/patient/care-plans/create", methods=["POST"])
@role_required("patient")
def create_plan():
    try:
        data = CreateCarePlanSchema(**request.form.to_dict())
        create_care_plan(
            session["user_id"],
            data.doctor_id,
            data.title,
            data.appointment_dates,
            data.notes,
        )
    except (ValidationError, ValueError) as err:
        flash(error_message(err), "danger")
    else:
        flash("Care plan submitted to doctor for review.", "success")
    return redirect(url_for("patient.dashboard"))


@patient_bp.route("/patient/billing/<int:bill_id>")
@role_required("patient")
def billing_detail(bill_id):
    try:
        bill = get_patient_billing_detail(bill_id, session["user_id"])
    except ValueError as e:
        flash(error_message(e), "danger")
        return redirect(url_for("patient.dashboard"))
    return render_template("billing_detail.html", bill=bill)


@patient_bp.route("/patient/appointments/<int:appointment_id>/feedback", methods=["POST"])
@role_required("patient")
def submit_feedback(appointment_id):
    try:
        data = FeedbackSchema.model_validate(request.form.to_dict())
        submit_appointment_feedback(
            appointment_id, session["user_id"], data.rating, data.comments
        )
        flash("Thank you! Your feedback has been submitted.", "success")
    except (ValidationError, ValueError) as e:
        flash(error_message(e), "danger")
    return redirect(url_for("patient.dashboard"))