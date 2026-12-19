"""Tests for doctor workspace, schedule, profile edge cases, and care plans."""
from datetime import datetime

import pytest

from src.model.database import db
from src.model.models import CarePlan, Doctor, DoctorSchedule
from src.model.services import (
    doctor_reject_care_plan,
    doctor_update_care_plan,
    get_doctor_workspace_data,
    update_doctor_profile,
    update_doctor_schedule,
)

AHMAD, SAKR = "dr.ahmad@clinic.com", "dr.sakr@clinic.com"
MONDAY = 0


def test_workspace_filters_sorts_and_handles_missing_doctor(uid, make_slot, make_appointment, make_care_plan):
    early, late = make_slot(MONDAY, 9, 0), make_slot(MONDAY, 15, 0)
    a_late = make_appointment(status="accepted", date_time=late)
    a_early = make_appointment(status="accepted", date_time=early)
    p_early = make_appointment(status="pending", date_time=early)
    make_appointment(status="cancelled", date_time=late)
    make_appointment(doctor=SAKR, status="accepted", date_time=early)

    old_plan = make_care_plan(title="Old", created_at=datetime(2026, 12, 1))
    new_plan = make_care_plan(title="New", created_at=datetime(2026, 12, 10))
    make_care_plan(doctor=SAKR, title="Other")

    data = get_doctor_workspace_data(uid(AHMAD))
    assert [a.appointment_id for a in data["appointments"]] == [a_early.appointment_id, a_late.appointment_id]
    assert [a.appointment_id for a in data["pending_requests"]] == [p_early.appointment_id]
    assert [p.plan_id for p in data["care_plans"]] == [new_plan.plan_id, old_plan.plan_id]

    with pytest.raises(ValueError, match="could not be found"):
        get_doctor_workspace_data(9999)


def test_update_schedule_creates_normalises_and_keeps_one_row(uid, make_doctor):
    update_doctor_schedule(uid(AHMAD), " 8:30 - 16:00 ", "12:00-12:30, 13:00-13:15", "friday, Friday")
    rows = DoctorSchedule.query.filter_by(doctor_id=uid(AHMAD)).all()
    assert len(rows) == 1
    assert (rows[0].working_hours, rows[0].break_times, rows[0].unavailable_days) == (
        "08:30-16:00", "12:00-12:30,13:00-13:15", "Friday",
    )

    new_doc = make_doctor(schedule=None)
    update_doctor_schedule(new_doc, "09:00-17:00", None, None)
    row = DoctorSchedule.query.filter_by(doctor_id=new_doc).one()
    assert (row.working_hours, row.break_times, row.unavailable_days) == ("09:00-17:00", "", "")


@pytest.mark.parametrize("hours, breaks, days, match", [
    ("", "", "", "Working hours is required"),
    ("9-17", "", "", "not a valid time"),
    ("17:00-09:00", "", "", "start time must be before"),
    ("09:00-17:00", "08:00-09:30", "", "inside your working hours"),
    ("09:00-17:00", "", "Funday", "not a day of the week"),
])
def test_update_schedule_rejects_invalid_input(uid, hours, breaks, days, match):
    with pytest.raises(ValueError, match=match):
        update_doctor_schedule(uid(AHMAD), hours, breaks, days)
    row = DoctorSchedule.query.filter_by(doctor_id=uid(AHMAD)).one()
    assert row.working_hours == "09:00-17:00"


def test_update_profile_edge_cases(uid):
    doc = update_doctor_profile(uid(AHMAD), "  Dr. A  ", "  Neurology  ", None, "Offline")
    assert (doc.name, doc.specialty, doc.alma_mater, doc.live_status) == ("Dr. A", "Neurology", "", "Offline")

    with pytest.raises(ValueError, match="Live status must be"):
        update_doctor_profile(uid(AHMAD), "Dr. X", "Cardiology", "", "Busy")
    with pytest.raises(ValueError, match="Name is required"):
        update_doctor_profile(uid(AHMAD), "   ", "Cardiology", "", "Available")
    assert db.session.get(Doctor, uid(AHMAD)).name == "Dr. A"


def test_care_plan_update_and_reject(uid, make_care_plan):
    plan = make_care_plan(title="Old", notes="old notes")
    updated = doctor_update_care_plan(
        plan.plan_id, uid(AHMAD), "  New  ", "2026-12-28 10:00 , , 2027-01-04 10:00", ""
    )
    assert (updated.title, updated.appointment_dates, updated.notes, updated.status) == (
        "New", "2026-12-28 10:00, 2027-01-04 10:00", None, "edited",
    )

    with pytest.raises(ValueError, match="at least one appointment date"):
        doctor_update_care_plan(plan.plan_id, uid(AHMAD), "Bad", " , ")

    doctor_reject_care_plan(plan.plan_id, uid(AHMAD), "Duplicate")
    saved = db.session.get(CarePlan, plan.plan_id)
    assert saved.status == "rejected" and "[Rejected]: Duplicate" in saved.notes

    other_plan = make_care_plan(doctor=SAKR)
    with pytest.raises(ValueError, match="Unauthorized or plan not found"):
        doctor_update_care_plan(other_plan.plan_id, uid(AHMAD), "Nope", "2026-12-28 10:00")
    with pytest.raises(ValueError, match="Unauthorized or plan not found"):
        doctor_reject_care_plan(other_plan.plan_id, uid(AHMAD))