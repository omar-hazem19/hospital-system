"""Tests for doctor routes: dashboard, schedule, profile, and care plans."""
import pytest

from src.model.database import db
from src.model.models import CarePlan, Doctor, DoctorSchedule, User
from tests.base import VALID_PROFILE

AHMAD, SAKR, PATIENT, DESK = (
    "dr.ahmad@clinic.com", "dr.sakr@clinic.com", "patient@clinic.com", "desk@clinic.com",
)
DASHBOARD = "/doctor/dashboard"
PROTECTED = [
    ("get", DASHBOARD),
    ("post", "/doctor/schedule"),
    ("post", "/doctor/profile"),
    ("post", "/doctor/care-plans/1/edit"),
    ("post", "/doctor/care-plans/1/reject"),
]


@pytest.mark.parametrize("method, url", PROTECTED)
def test_access_control(client, login_as, redirect_path, endpoint_url, method, url):
    assert redirect_path(getattr(client, method)(url)) == endpoint_url("auth.login")

    login_as(PATIENT)
    assert redirect_path(getattr(client, method)(url)) == endpoint_url("patient.dashboard")

    login_as(DESK)
    assert redirect_path(getattr(client, method)(url)) == endpoint_url("appointment.frontdesk_book")


def test_deactivated_user_is_signed_out(client, login_as, redirect_path, endpoint_url):
    login_as(AHMAD)
    User.query.filter_by(email=AHMAD).one().status = "deactivated"
    db.session.commit()

    resp = client.get(DASHBOARD)
    assert redirect_path(resp) == endpoint_url("auth.login")
    with client.session_transaction() as sess:
        assert "user_id" not in sess


def test_dashboard_renders(client, login_as):
    login_as(AHMAD)
    assert client.get(DASHBOARD).status_code == 200


def test_update_schedule_route(client, login_as, uid, flashes):
    login_as(AHMAD)
    resp = client.post("/doctor/schedule", data={
        "working_hours": "08:00-16:00",
        "break_times": "12:00-13:00",
        "unavailable_days": "Sunday",
        "doctor_id": uid(SAKR),  # ignored in favour of session user
    })
    assert resp.status_code == 302
    assert flashes()[0][0] == "success"
    assert DoctorSchedule.query.filter_by(doctor_id=uid(AHMAD)).one().working_hours == "08:00-16:00"
    assert DoctorSchedule.query.filter_by(doctor_id=uid(SAKR)).one().working_hours == "09:00-17:00"

    client.post("/doctor/schedule", data={"working_hours": ""})
    assert flashes()[0][0] == "danger"
    assert client.get("/doctor/schedule").status_code == 405


def test_update_profile_route(client, login_as, uid, flashes):
    login_as(AHMAD)
    resp = client.post("/doctor/profile", data=VALID_PROFILE)
    assert resp.status_code == 302
    assert flashes()[0][0] == "success"
    assert db.session.get(Doctor, uid(AHMAD)).name == VALID_PROFILE["name"]

    client.post("/doctor/profile", data={**VALID_PROFILE, "live_status": "Busy"})
    assert flashes()[0][0] == "danger"


def test_edit_and_reject_care_plan_routes(client, login_as, make_care_plan, flashes):
    login_as(AHMAD)
    plan = make_care_plan()

    resp = client.post(f"/doctor/care-plans/{plan.plan_id}/edit", data={
        "title": "Updated plan",
        "appointment_dates": "2026-12-28 10:00",
        "notes": "Bring reports",
    })
    assert resp.status_code == 302
    assert flashes()[0][0] == "success"
    saved = db.session.get(CarePlan, plan.plan_id)
    assert (saved.title, saved.status) == ("Updated plan", "edited")

    client.post(f"/doctor/care-plans/{plan.plan_id}/edit", data={"title": "ab", "appointment_dates": ""})
    assert flashes()[0][0] == "danger"

    client.post(f"/doctor/care-plans/{plan.plan_id}/reject", data={"reason": "Duplicate"})
    assert flashes()[0][0] == "warning"
    assert db.session.get(CarePlan, plan.plan_id).status == "rejected"

    other = make_care_plan(doctor=SAKR)
    client.post(f"/doctor/care-plans/{other.plan_id}/reject", data={"reason": "Nope"})
    assert flashes()[0][0] == "danger"
    assert db.session.get(CarePlan, other.plan_id).status == "pending"