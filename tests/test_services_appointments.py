"""Tests for reschedule, cancel, and doctor accept/decline services."""
import pytest

from src.model.database import db
from src.model.models import Appointment
from src.model.services import (
    cancel_appointment,
    reschedule_appointment,
    review_appointment_request,
)

AHMAD, SAKR = "dr.ahmad@clinic.com", "dr.sakr@clinic.com"
PATIENT, DESK, ADMIN = "patient@clinic.com", "desk@clinic.com", "admin@clinic.com"
MONDAY, FRIDAY = 0, 4


def stored(appt):
    return db.session.get(Appointment, appt.appointment_id)


def test_reschedule_happy_path_and_own_slot(uid, make_slot, make_appointment):
    slot = make_slot(MONDAY, 10, 0)
    new_slot = make_slot(MONDAY, 11, 0)
    appt = make_appointment(status="accepted", date_time=slot)

    result = reschedule_appointment(appt.appointment_id, uid(PATIENT), new_slot)
    assert (result.date_time, stored(appt).status) == (new_slot, "pending")

    same = reschedule_appointment(appt.appointment_id, uid(PATIENT), new_slot)
    assert (same.date_time, same.status) == (new_slot, "pending")


@pytest.mark.parametrize("status", ["declined", "cancelled", "completed"])
def test_reschedule_rejects_inactive_appointments(uid, make_slot, make_appointment, status):
    old_slot = make_slot(MONDAY, 10, 0)
    appt = make_appointment(status=status, date_time=old_slot)

    with pytest.raises(ValueError, match=f"A {status} appointment cannot be rescheduled"):
        reschedule_appointment(appt.appointment_id, uid(PATIENT), make_slot(MONDAY, 11, 0))
    assert (stored(appt).date_time, stored(appt).status) == (old_slot, status)


def test_reschedule_checks_owner_clash_and_schedule(uid, make_slot, make_appointment, make_patient):
    appt = make_appointment(status="accepted", date_time=make_slot(MONDAY, 10, 0))
    other = make_patient()
    make_appointment(patient=other, status="accepted", date_time=make_slot(MONDAY, 11, 0))
    make_appointment(patient=other, status="cancelled", date_time=make_slot(MONDAY, 12, 0))

    with pytest.raises(ValueError, match="could not be found"):
        reschedule_appointment(appt.appointment_id, uid(other), make_slot(MONDAY, 12, 0))
    with pytest.raises(ValueError, match="slot has just been taken"):
        reschedule_appointment(appt.appointment_id, uid(PATIENT), make_slot(MONDAY, 11, 0))
    with pytest.raises(ValueError, match="not available on"):
        reschedule_appointment(appt.appointment_id, uid(PATIENT), make_slot(FRIDAY, 10, 0))

    assert reschedule_appointment(appt.appointment_id, uid(PATIENT), make_slot(MONDAY, 12, 0)).status == "pending"


@pytest.mark.parametrize("role, actor", [
    ("patient", PATIENT), ("doctor", AHMAD), ("front_desk", DESK), ("admin", ADMIN),
])
def test_cancel_allowed_roles_and_bills(uid, make_appointment, role, actor):
    appt = make_appointment(status="accepted", bills=("Estimated", "Paid"))

    cancel_appointment(appt.appointment_id, uid(actor), role)

    assert stored(appt).status == "cancelled"
    assert sorted(b.status for b in stored(appt).bills) == ["Cancelled", "Paid"]


def test_cancel_rejects_unauthorised_and_inactive(uid, make_appointment, make_patient):
    appt = make_appointment(status="pending")
    with pytest.raises(ValueError, match="not allowed to cancel"):
        cancel_appointment(appt.appointment_id, uid(make_patient()), "patient")
    with pytest.raises(ValueError, match="not allowed to cancel"):
        cancel_appointment(appt.appointment_id, uid(SAKR), "doctor")
    with pytest.raises(ValueError, match="not allowed to cancel"):
        cancel_appointment(appt.appointment_id, uid(PATIENT), "doctor")

    done = make_appointment(status="completed")
    with pytest.raises(ValueError, match="cannot be cancelled"):
        cancel_appointment(done.appointment_id, uid(PATIENT), "patient")


def test_review_accept_and_decline_bills(uid, make_appointment):
    accepted = make_appointment(bills=("Estimated",))
    review_appointment_request(accepted.appointment_id, uid(AHMAD), "  ACCEPTED ")
    assert stored(accepted).status == "accepted"
    assert [b.status for b in stored(accepted).bills] == ["Estimated"]

    declined = make_appointment(bills=("Estimated", "Paid"))
    review_appointment_request(declined.appointment_id, uid(AHMAD), "declined")
    assert stored(declined).status == "declined"
    assert sorted(b.status for b in stored(declined).bills) == ["Cancelled", "Paid"]


def test_review_rejects_bad_decision_wrong_doctor_or_handled(uid, make_appointment):
    appt = make_appointment(status="pending")
    with pytest.raises(ValueError, match="Decision must be"):
        review_appointment_request(appt.appointment_id, uid(AHMAD), "maybe")
    with pytest.raises(ValueError, match="could not be found"):
        review_appointment_request(appt.appointment_id, uid(SAKR), "accepted")

    handled = make_appointment(status="accepted")
    with pytest.raises(ValueError, match="already been handled"):
        review_appointment_request(handled.appointment_id, uid(AHMAD), "declined")