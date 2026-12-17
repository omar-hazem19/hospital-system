"""Patient dashboard and profile update (FR-02, FR-03, FR-17)."""
from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from pydantic import ValidationError

from controller.routes.auth import role_required
from model.schemas import PatientProfileSchema, error_message
from model.services import get_patient_dashboard_data, update_patient_profile, get_billing_statement_detail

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
    return render_template("patient_dashboard.html",
                           patient=data["patient"], appointments=data["appointments"],
                           records=data["records"], prescriptions=data["prescriptions"],
                           bills=data["bills"])


@patient_bp.route("/patient/profile", methods=["POST"])
@role_required("patient")
def update_profile():
    try:
        data = PatientProfileSchema(
            name=request.form.get("name"),
            emergency_contact=request.form.get("emergency_contact", ""),
            insurance_info=request.form.get("insurance_info", ""),
        )
        update_patient_profile(session["user_id"], data.name,
                               data.emergency_contact, data.insurance_info)
        flash("Your profile has been updated.", "success")
    except (ValidationError, ValueError) as e:
        flash(error_message(e), "danger")
    return redirect(url_for("patient.dashboard"))

# FR-17
@patient_bp.route("/patient/bills/<int:bill_id>")
@role_required("patient")
def bill_detail(bill_id):
    try: 
        bill = get_billing_statement_detail(bill_id, session["user_id"])
    except ValueError as e:
        flash(error_message(e), "danger")
        return redirect(url_for("patient.dashboard"))
    return render_template("bills.html", bill=bill)
