from datetime import datetime, timedelta

import pytest

from tests.helpers import login_session
from tests.test_services_patient import _seed_billing_and_appointments

from model.database import db
from model.models import Appointment, BillingStatement, Doctor, Feedback, Patient, User
from model.services import get_patient_billing_detail, submit_appointment_feedback


def _seed_billing_and_appointments():
    u1 = User(email="p1@test.com", role="patient", status="active")
    u1.set_password("password123")
    u2 = User(email="p2@test.com", role="patient", status="active")
    u2.set_password("password123")
    ud = User(email="doc@test.com", role="doctor", status="active")
    ud.set_password("password123")
    db.session.add_all([u1, u2, ud])
    db.session.flush()

    p1 = Patient(patient_id=u1.user_id, name="Alice", insurance_info="Acme #123")
    p2 = Patient(patient_id=u2.user_id, name="Bob", insurance_info="")
    doc = Doctor(doctor_id=ud.user_id, name="House", specialty="Diagnostics", consultation_fee=100.0)
    db.session.add_all([p1, p2, doc])
    db.session.flush()

    completed_appt = Appointment(
        patient_id=p1.patient_id, doctor_id=doc.doctor_id,
        date_time=datetime.now() - timedelta(days=1),
        type="Consultation", status="completed",
    )
    pending_appt = Appointment(
        patient_id=p1.patient_id, doctor_id=doc.doctor_id,
        date_time=datetime.now() + timedelta(days=2),
        type="Follow-up", status="pending",
    )
    db.session.add_all([completed_appt, pending_appt])
    db.session.flush()

    bill = BillingStatement(
        patient_id=p1.patient_id, appointment_id=completed_appt.appointment_id,
        date=datetime.now(), amount=100.0, status="Issued",
        details="Consultation with Dr. House (Diagnostics): $100.00",
    )
    db.session.add(bill)
    db.session.commit()
    return p1, p2, completed_appt, pending_appt, bill


def test_billing_detail_service_returns_own_bill(app):
    p1, _, _, _, bill = _seed_billing_and_appointments()
    fetched = get_patient_billing_detail(bill.bill_id, p1.patient_id)
    assert fetched.bill_id == bill.bill_id
    assert fetched.amount == 100.0


def test_billing_detail_service_blocks_other_patient(app):
    _, p2, _, _, bill = _seed_billing_and_appointments()
    with pytest.raises(ValueError, match="Billing statement not found"):
        get_patient_billing_detail(bill.bill_id, p2.patient_id)


def test_submit_feedback_success(app):
    p1, _, completed_appt, _, _ = _seed_billing_and_appointments()
    fb = submit_appointment_feedback(
        completed_appt.appointment_id, p1.patient_id,
        rating=5, comments="  Great doctor!  ",
    )
    assert fb.rating == 5
    assert fb.comments == "Great doctor!"
    assert Feedback.query.count() == 1


def test_submit_feedback_rejects_incomplete_appointment(app):
    p1, _, _, pending_appt, _ = _seed_billing_and_appointments()
    with pytest.raises(ValueError, match="after an appointment is completed"):
        submit_appointment_feedback(pending_appt.appointment_id, p1.patient_id, rating=4)


def test_submit_feedback_rejects_duplicate(app):
    p1, _, completed_appt, _, _ = _seed_billing_and_appointments()
    submit_appointment_feedback(completed_appt.appointment_id, p1.patient_id, rating=5)
    with pytest.raises(ValueError, match="already submitted feedback"):
        submit_appointment_feedback(completed_appt.appointment_id, p1.patient_id, rating=3)
