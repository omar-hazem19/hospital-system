"""Doctor search, booking, rescheduling, cancelling, decisions, front desk."""
from datetime import datetime

from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from pydantic import ValidationError

from controller.routes.auth import home_for_role, login_required, role_required

from model.schemas import BookingSchema, error_message
from model.services import (book_appointment, cancel_appointment,
                            frontdesk_book_appointment, get_billing_estimate,
                            get_doctor, reschedule_appointment,
                            review_appointment_request, search_doctors)

appointment_bp = Blueprint("appointment", __name__)


def _parse_datetime(text):
    """Parse the value of an <input type="datetime-local"> field."""
    try:
        return datetime.fromisoformat((text or "").strip())
    except ValueError:
        raise ValueError("Please enter a valid date and time.")


@appointment_bp.route("/doctors")
def search():
    specialty = request.args.get("specialty", "").strip()
    q = request.args.get("q", "").strip()
    doctors = search_doctors(specialty=specialty or None, query=q or None)
    return render_template("doctor_search.html", doctors=doctors, specialty=specialty, q=q)


@appointment_bp.route("/appointments/book", methods=["GET", "POST"])
@role_required("patient")
def book():
    if request.method == "POST":
        raw_doctor_id = request.form.get("doctor_id", "")
        appt_type = request.form.get("type") or "Consultation"
        try:
            data = BookingSchema(
                doctor_id=raw_doctor_id,
                date_time=request.form.get("date_time"),
                type=appt_type,
            )
            book_appointment(session["user_id"], data.doctor_id, data.date_time, data.type)
            flash("Your appointment request was sent. The doctor will confirm it soon.", "success")
            return redirect(url_for("patient.dashboard"))
        except (ValidationError, ValueError) as e:
            flash(error_message(e), "danger")
            try:
                doctor_id = int(raw_doctor_id)
            except (TypeError, ValueError):
                return redirect(url_for("appointment.search"))
            return redirect(url_for("appointment.book", doctor_id=doctor_id, type=appt_type))

    # GET: show the booking form with the price estimate
    doctor_id = request.args.get("doctor_id", type=int)
    appt_type = request.args.get("type") or "Consultation"
    if doctor_id is None:
        flash("Please choose a doctor first.", "warning")
        return redirect(url_for("appointment.search"))
    try:
        doctor = get_doctor(doctor_id)
        estimate = get_billing_estimate(doctor_id, appt_type)
    except ValueError as e:
        flash(error_message(e), "danger")
        return redirect(url_for("appointment.search"))
    return render_template("book_appointment.html", doctor=doctor,
                           estimate=estimate, appt_type=appt_type)


@appointment_bp.route("/appointments/<int:appointment_id>/reschedule", methods=["POST"])
@role_required("patient")
def reschedule(appointment_id):
    try:
        new_dt = _parse_datetime(request.form.get("new_date_time"))
        reschedule_appointment(appointment_id, session["user_id"], new_dt)
        flash("Appointment rescheduled. The doctor needs to confirm the new time.", "success")
    except (ValidationError, ValueError) as e:
        flash(error_message(e), "danger")
    return redirect(url_for("patient.dashboard"))


@appointment_bp.route("/appointments/<int:appointment_id>/cancel", methods=["POST"])
@login_required
def cancel(appointment_id):
    role = session.get("role")
    try:
        cancel_appointment(appointment_id, session["user_id"], role)
        flash("The appointment has been cancelled.", "success")
    except (ValidationError, ValueError) as e:
        flash(error_message(e), "danger")
    return redirect(home_for_role(role))


@appointment_bp.route("/appointments/<int:appointment_id>/decision", methods=["POST"])
@role_required("doctor")
def decision(appointment_id):
    try:
        choice = (request.form.get("decision") or "").strip()
        result = review_appointment_request(appointment_id, session["user_id"], choice)
        flash(f"Request {result.status}.", "success")
    except (ValidationError, ValueError) as e:
        flash(error_message(e), "danger")
    return redirect(url_for("doctor.dashboard"))


@appointment_bp.route("/frontdesk/book", methods=["GET", "POST"])
@role_required("front_desk", "admin")
def frontdesk_book():
    if request.method == "POST":
        try:
            data = BookingSchema( #using the appointment schema 
                doctor_id=request.form.get("doctor_id"),
                date_time=request.form.get("date_time"),
                type=request.form.get("type") or "Consultation",
            )
            appt, temp_password = frontdesk_book_appointment(
                request.form.get("patient_email"), request.form.get("patient_name"),
                data.doctor_id, data.date_time, data.type)
            msg = (f"Booked {appt.patient.name} with {appt.doctor.name} on "
                   f"{appt.date_time.strftime('%d %b %Y at %H:%M')} (awaiting doctor approval).")
            if temp_password:
                msg += f" Temporary password: {temp_password}"
            flash(msg, "success")
            
        except (ValidationError, ValueError) as e:
            flash(error_message(e), "danger")
        return redirect(url_for("appointment.frontdesk_book"))

    return render_template("frontdesk_book.html", doctors=search_doctors())