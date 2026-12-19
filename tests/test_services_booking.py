"""Tests for booking services: doctor lookup, search, estimates, and booking."""
from datetime import datetime, timedelta, timezone

import pytest

from src.model.database import db
from src.model.models import Appointment, BillingStatement
from src.model.services import (
    book_appointment,
    get_billing_estimate,
    get_doctor,
    search_doctors,
)

AHMAD, SAKR, PATIENT = "dr.ahmad@clinic.com", "dr.sakr@clinic.com", "patient@clinic.com"
MONDAY, FRIDAY, SATURDAY = 0, 4, 5


@pytest.fixture
def book(uid):
    return lambda slot, doctor=AHMAD, patient=PATIENT, appt_type="Consultation": (
        book_appointment(uid(patient), uid(doctor), slot, appt_type)
    )


def test_get_doctor_valid_and_missing(uid):
    assert get_doctor(uid(AHMAD)).name == "Dr. Haitham Ahmad"
    with pytest.raises(ValueError, match="could not be found"):
        get_doctor(9999)


def test_search_doctors(make_doctor):
    make_doctor(name="Dr. Aaron Zed", specialty="Neurology")
    assert [d.name for d in search_doctors()] == [
        "Dr. Aaron Zed",
        "Dr. Haitham Ahmad",
        "Dr. Khalid Sakr",
    ]
    assert [d.name for d in search_doctors(specialty="  cardio ")] == ["Dr. Haitham Ahmad"]
    assert [d.name for d in search_doctors(query="sakr")] == ["Dr. Khalid Sakr"]
    assert search_doctors(specialty="Cardiology", query="Sakr") == []
    assert len(search_doctors(specialty="   ", query="")) == 3


def test_get_billing_estimate(uid, make_doctor):
    assert get_billing_estimate(uid(AHMAD), "Consultation") == 150.0
    assert get_billing_estimate(uid(AHMAD), "Follow-up") == 90.0
    assert get_billing_estimate(make_doctor(fee=33.33), "Follow-up") == 20.0

    with pytest.raises(ValueError, match="Consultation or Follow-up"):
        get_billing_estimate(uid(AHMAD), "Surgery")
    with pytest.raises(ValueError, match="could not be found"):
        get_billing_estimate(9999, "Consultation")


def test_book_creates_pending_appointment_and_bill(uid, make_slot, book):
    slot = make_slot(MONDAY, 10, 0)
    appt = book(slot.replace(second=45, microsecond=999, tzinfo=timezone.utc), appt_type="Follow-up")

    saved = db.session.get(Appointment, appt.appointment_id)
    assert saved.status == "pending"
    assert saved.date_time == slot and saved.date_time.tzinfo is None

    bill = BillingStatement.query.filter_by(appointment_id=appt.appointment_id).one()
    assert (bill.status, bill.amount, bill.patient_id) == ("Estimated", 90.0, uid(PATIENT))


@pytest.mark.parametrize("hour, minute", [(9, 0), (12, 30), (14, 0), (16, 30)])
def test_book_allows_boundary_slots_and_other_doctors(make_slot, book, hour, minute):
    slot = make_slot(MONDAY, hour, minute)
    assert book(slot, doctor=AHMAD).status == "pending"
    assert book(slot, doctor=SAKR).status == "pending"


def test_book_allows_saturday_for_dr_sakr(make_slot, book):
    assert book(make_slot(SATURDAY, 10, 0), doctor=SAKR).status == "pending"


@pytest.mark.parametrize("slot_args, match", [
    ((FRIDAY, 10, 0), "not available on"),
    ((SATURDAY, 10, 0), "not available on"),
    ((MONDAY, 8, 30), "works 09:00-17:00"),
    ((MONDAY, 17, 0), "works 09:00-17:00"),
    ((MONDAY, 13, 0), "on a break"),
    ((MONDAY, 10, 15), "hour or half hour"),
])
def test_book_rejects_invalid_schedule_slots(make_slot, book, slot_args, match):
    with pytest.raises(ValueError, match=match):
        book(make_slot(*slot_args))


def test_book_rejects_past_time_and_unpublished_hours(uid, make_doctor, make_slot, book):
    with pytest.raises(ValueError, match="in the future"):
        book(datetime.now() - timedelta(minutes=5))

    no_hours = make_doctor(name="Dr. NoHours", schedule=None)
    with pytest.raises(ValueError, match="has not published working hours"):
        book_appointment(uid(PATIENT), no_hours, make_slot(MONDAY, 10, 0), "Consultation")


def test_book_prevents_double_booking_active_slots_only(uid, make_slot, make_appointment, make_patient):
    slot = make_slot(MONDAY, 10, 0)
    make_appointment(status="accepted", date_time=slot)

    with pytest.raises(ValueError, match="slot has just been taken"):
        book_appointment(uid(make_patient()), uid(AHMAD), slot, "Consultation")
    assert Appointment.query.count() == 1
    assert BillingStatement.query.count() == 1

    cancelled_slot = make_slot(MONDAY, 11, 0)
    make_appointment(status="cancelled", date_time=cancelled_slot)
    assert book_appointment(uid(make_patient()), uid(AHMAD), cancelled_slot, "Consultation").status == "pending"


def test_book_rejects_bad_inputs_and_rolls_back_on_commit_error(uid, make_slot, book, fail_commit):
    slot = make_slot(MONDAY, 10, 0)
    with pytest.raises(ValueError, match="Consultation or Follow-up"):
        book(slot, appt_type="Surgery")
    with pytest.raises(ValueError, match="patient could not be found"):
        book_appointment(uid(AHMAD), uid(SAKR), slot, "Consultation")
    with pytest.raises(ValueError, match="doctor could not be found"):
        book_appointment(uid(PATIENT), 9999, slot, "Consultation")

    rollback = fail_commit()
    with pytest.raises(ValueError, match="could not save your changes"):
        book(slot)
    rollback.assert_called_once()