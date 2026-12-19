"""Data access for Appointment, BillingStatement and Feedback rows."""
from src.model.database import db
from src.model.models import Appointment, BillingStatement, Feedback


# --- appointments

def get_by_id(appointment_id):
    return db.session.get(Appointment, appointment_id)


def add(appointment):
    """Add the appointment and flush so ``appointment_id`` is available for its bill."""
    db.session.add(appointment)
    db.session.flush()
    return appointment


def find_clash(doctor_id, date_time, statuses, exclude_appointment_id=None):
    """First appointment of this doctor at exactly ``date_time`` whose status is in ``statuses``."""
    clash = Appointment.query.filter(
        Appointment.doctor_id == doctor_id,
        Appointment.date_time == date_time,
        Appointment.status.in_(statuses),
    )
    if exclude_appointment_id is not None:
        clash = clash.filter(Appointment.appointment_id != exclude_appointment_id)
    return clash.first()


def list_for_patient(patient_id):
    return (Appointment.query.filter_by(patient_id=patient_id)
            .order_by(Appointment.date_time.desc()).all())


def list_for_doctor(doctor_id, status):
    return (Appointment.query.filter_by(doctor_id=doctor_id, status=status)
            .order_by(Appointment.date_time).all())


def list_from(statuses, start):
    """Appointments with a status in ``statuses`` starting at or after ``start``."""
    return (Appointment.query
            .filter(Appointment.status.in_(statuses), Appointment.date_time >= start)
            .order_by(Appointment.date_time).all())


# --- billing statements

def get_bill(bill_id):
    return db.session.get(BillingStatement, bill_id)


def list_bills_for_patient(patient_id):
    return (BillingStatement.query.filter_by(patient_id=patient_id)
            .order_by(BillingStatement.date.desc()).all())


def add_bill(bill):
    db.session.add(bill)
    return bill


# --- feedback

def get_feedback(appointment_id):
    return Feedback.query.filter_by(appointment_id=appointment_id).first()


def add_feedback(feedback):
    db.session.add(feedback)
    return feedback
