"""Patient charts, diagnoses and prescriptions (FR-03, FR-09, FR-10, FR-11, FR-13)."""
from flask import (Blueprint, Response, flash, redirect, render_template, request,
                   session, url_for)
from pydantic import ValidationError

from src.controller.routes.auth import home_for_role, role_required
from src.model.schemas import ClinicalRecordSchema, error_message
from src.model.services import (export_patient_records_csv, get_appointment_for_doctor,
                                get_patient_chart, log_audit_event, save_clinical_record)

clinical_bp = Blueprint("clinical", __name__)


@clinical_bp.route("/clinical/patient/<int:patient_id>")
@role_required("doctor")
def patient_chart(patient_id):
    try:
        chart = get_patient_chart(patient_id)
        log_audit_event(session["user_id"], "VIEW", "MedicalRecord", patient_id)
    except ValueError as e:
        flash(error_message(e), "danger")
        return redirect(url_for("doctor.dashboard"))
    return render_template("clinical_note.html", patient=chart["patient"],
                           records=chart["records"], prescriptions=chart["prescriptions"],
                           appointment=None)


@clinical_bp.route("/clinical/patient/<int:patient_id>/export")
@role_required("doctor", "admin")
def export_patient(patient_id):
    try:
        csv_text = export_patient_records_csv(patient_id, session["user_id"])
    except ValueError as e:
        flash(error_message(e), "danger")
        return redirect(home_for_role(session.get("role")))
    # The BOM makes Excel read the file as UTF-8 (Arabic names, accents).
    return Response("\ufeff" + csv_text, mimetype="text/csv",
                    headers={"Content-Disposition":
                             f"attachment; filename=patient_{patient_id}_records.csv"})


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
            saved = save_clinical_record(appointment_id, session["user_id"], data.diagnosis,
                                         data.clinical_notes, data.prescription_details)
            log_audit_event(session["user_id"], "MODIFY", "MedicalRecord", saved.record_id)
            flash("Clinical entry saved and the appointment is marked completed.", "success")
            return redirect(url_for("doctor.dashboard"))
        except (ValidationError, ValueError) as e:
            flash(error_message(e), "danger")
            return redirect(url_for("clinical.record", appointment_id=appointment_id))

    try:
        appointment = get_appointment_for_doctor(appointment_id, session["user_id"])
        chart = get_patient_chart(appointment.patient_id)
        log_audit_event(session["user_id"], "VIEW", "MedicalRecord", appointment.patient_id)
    except ValueError as e:
        flash(error_message(e), "danger")
        return redirect(url_for("doctor.dashboard"))
    return render_template("clinical_note.html", patient=chart["patient"],
                           records=chart["records"], prescriptions=chart["prescriptions"],
                           appointment=appointment)