"""Patient charts, diagnoses and prescriptions (FR-03, FR-09, FR-10, FR-11)."""
from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from pydantic import ValidationError

from controller.routes.auth import role_required
from model.schemas import ClinicalRecordSchema, error_message
from model.services import (get_appointment_for_doctor, get_patient_chart,
                                save_clinical_record)

clinical_bp = Blueprint("clinical", __name__)


@clinical_bp.route("/clinical/patient/<int:patient_id>")
@role_required("doctor")
def patient_chart(patient_id):
    try:
        chart = get_patient_chart(patient_id)
    except ValueError as e:
        flash(error_message(e), "danger")
        return redirect(url_for("doctor.dashboard"))
    return render_template("clinical_note.html", patient=chart["patient"],
                           records=chart["records"], prescriptions=chart["prescriptions"],
                           appointment=None)


@clinical_bp.route("/clinical/appointment/<int:appointment_id>/record", methods=["GET", "POST"])
@role_required("doctor")
def record(appointment_id):
    if request.method == "POST":
        try:
            data = ClinicalRecordSchema(
                diagnosis=request.form.get("diagnosis"),
                clinical_notes=request.form.get("clinical_notes"),
                prescription_details=request.form.get("prescription_details"),
            )
            save_clinical_record(appointment_id, session["user_id"], data.diagnosis,
                                 data.clinical_notes, data.prescription_details)
            flash("Clinical entry saved and the appointment is marked completed.", "success")
            return redirect(url_for("doctor.dashboard"))
        except (ValidationError, ValueError) as e:
            flash(error_message(e), "danger")
            return redirect(url_for("clinical.record", appointment_id=appointment_id))

    try:
        appointment = get_appointment_for_doctor(appointment_id, session["user_id"])
        chart = get_patient_chart(appointment.patient_id)
    except ValueError as e:
        flash(error_message(e), "danger")
        return redirect(url_for("doctor.dashboard"))
    return render_template("clinical_note.html", patient=chart["patient"],
                           records=chart["records"], prescriptions=chart["prescriptions"],
                           appointment=appointment)
