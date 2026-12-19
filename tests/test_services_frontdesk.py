"""Tests for frontdesk_book_appointment (walk-in registration + booking)."""
from datetime import datetime, timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from src.model.models import Appointment, User
from src.model.services import frontdesk_book_appointment

AHMAD, PATIENT = "dr.ahmad@clinic.com", "patient@clinic.com"
MONDAY, FRIDAY = 0, 4
NEW_EMAIL = "new.walkin@example.com"


@pytest.fixture
def booking(uid, make_slot):
    return dict(
        patient_email=NEW_EMAIL,
        patient_name="New Walkin",
        doctor_id=uid(AHMAD),
        date_time=make_slot(MONDAY, 10, 0),
        appt_type="Consultation",
    )


def test_registers_new_patient_and_books(uid, booking):
    booking["patient_email"] = "  New.Walkin@Example.COM "
    booking["patient_name"] = "  New Walkin  "

    appt, temp_password = frontdesk_book_appointment(**booking)

    user = User.query.filter_by(email=NEW_EMAIL).one()
    assert (user.role, user.status, user.patient.name) == ("patient", "active", "New Walkin")
    assert temp_password and user.check_password(temp_password)
    assert (appt.patient_id, appt.doctor_id, appt.status) == (user.user_id, uid(AHMAD), "pending")


def test_reuses_existing_patient_and_blocks_staff(uid, booking):
    booking.update(patient_email="  PATIENT@clinic.com ", patient_name="Ignored Name")
    users_before = User.query.count()

    appt, temp_password = frontdesk_book_appointment(**booking)
    assert temp_password is None
    assert appt.patient_id == uid(PATIENT)
    assert appt.patient.name == "Sample Patient"
    assert User.query.count() == users_before

    booking["patient_email"] = "desk@clinic.com"
    with pytest.raises(ValueError, match="staff account"):
        frontdesk_book_appointment(**booking)


@pytest.mark.parametrize("overrides, match", [
    ({"patient_email": ""}, "Patient email is required"),
    ({"patient_email": "not-an-email"}, "valid patient email"),
    ({"patient_name": "   "}, "Patient name is required"),
])
def test_validation_rejects_bad_input(booking, overrides, match):
    booking.update(overrides)
    before = User.query.count()
    with pytest.raises(ValueError, match=match):
        frontdesk_book_appointment(**booking)
    assert User.query.count() == before


def test_failed_booking_rolls_back_new_patient(booking, make_slot, make_appointment):
    for override, match in [
        ({"date_time": datetime.now() - timedelta(days=1)}, "in the future"),
        ({"date_time": make_slot(FRIDAY, 10, 0)}, "not available on"),
        ({"appt_type": "Surgery"}, "Consultation or Follow-up"),
    ]:
        with pytest.raises(ValueError, match=match):
            frontdesk_book_appointment(**{**booking, **override})
        assert User.query.filter_by(email=NEW_EMAIL).first() is None

    make_appointment(status="accepted", date_time=booking["date_time"])
    with pytest.raises(ValueError, match="slot has just been taken"):
        frontdesk_book_appointment(**booking)
    assert User.query.filter_by(email=NEW_EMAIL).first() is None
    assert Appointment.query.count() == 1


def test_integrity_error_becomes_friendly_message(monkeypatch, booking):
    def boom(*args, **kwargs):
        raise IntegrityError("INSERT", {}, Exception("duplicate"))

    monkeypatch.setattr("src.model.services.book_appointment", boom)
    with pytest.raises(ValueError, match="just registered"):
        frontdesk_book_appointment(**booking)
    assert User.query.filter_by(email=NEW_EMAIL).first() is None