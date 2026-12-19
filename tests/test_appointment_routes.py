"""Tests for appointment routes: search, book, reschedule, cancel, decision, front desk."""
from src.model.database import db
from src.model.models import Appointment

AHMAD = "dr.ahmad@clinic.com"
PATIENT = "patient@clinic.com"
DESK = "desk@clinic.com"
MONDAY = 0


def _login_as(client, user_id, role):
    with client.session_transaction() as sess:
        sess["user_id"] = user_id
        sess["role"] = role


def test_doctor_search(client):
    res = client.get("/doctors?specialty=Cardiology&q=Ahmad")
    assert res.status_code == 200
    assert b"Ahmad" in res.data


def test_book_get_routes(client, uid):
    _login_as(client, uid(PATIENT), "patient")

    # Missing doctor_id -> redirect to search
    res = client.get("/appointments/book")
    assert res.status_code == 302
    assert "/doctors" in res.location

    # Non-existent doctor -> redirect to search
    res = client.get("/appointments/book?doctor_id=9999")
    assert res.status_code == 302
    assert "/doctors" in res.location

    # Valid doctor -> renders booking form
    res = client.get(f"/appointments/book?doctor_id={uid(AHMAD)}&type=Consultation")
    assert res.status_code == 200


def test_book_post_happy_and_errors(client, uid, make_slot):
    _login_as(client, uid(PATIENT), "patient")
    slot = make_slot(MONDAY, 10, 0).isoformat(timespec="minutes")

    # Happy path
    res = client.post("/appointments/book", data={
        "doctor_id": str(uid(AHMAD)),
        "date_time": slot,
        "type": "Consultation",
    })
    assert res.status_code == 302
    assert "/patient" in res.location or "dashboard" in res.location
    assert Appointment.query.count() == 1

    # Invalid doctor_id (non-integer) -> redirect to search
    res = client.post("/appointments/book", data={
        "doctor_id": "bad",
        "date_time": slot,
        "type": "Consultation",
    })
    assert res.status_code == 302
    assert "/doctors" in res.location

    # Valid doctor_id, invalid date_time -> redirect back to book form
    res = client.post("/appointments/book", data={
        "doctor_id": str(uid(AHMAD)),
        "date_time": "not-a-date",
        "type": "Consultation",
    })
    assert res.status_code == 302
    assert f"doctor_id={uid(AHMAD)}" in res.location


def test_reschedule_route(client, uid, make_slot, make_appointment):
    _login_as(client, uid(PATIENT), "patient")
    appt = make_appointment(status="accepted", date_time=make_slot(MONDAY, 10, 0))
    new_slot = make_slot(MONDAY, 11, 0).isoformat(timespec="minutes")

    # Invalid datetime format (_parse_datetime ValueError branch)
    res = client.post(
        f"/appointments/{appt.appointment_id}/reschedule",
        data={"new_date_time": "invalid-date"},
    )
    assert res.status_code == 302

    # Valid reschedule
    res = client.post(
        f"/appointments/{appt.appointment_id}/reschedule",
        data={"new_date_time": new_slot},
    )
    assert res.status_code == 302
    assert db.session.get(Appointment, appt.appointment_id).status == "pending"


def test_cancel_route(client, uid, make_appointment):
    _login_as(client, uid(PATIENT), "patient")
    appt = make_appointment(status="pending")

    # Valid cancel
    res = client.post(f"/appointments/{appt.appointment_id}/cancel")
    assert res.status_code == 302
    assert db.session.get(Appointment, appt.appointment_id).status == "cancelled"

    # Error branch (already cancelled)
    res = client.post(f"/appointments/{appt.appointment_id}/cancel")
    assert res.status_code == 302


def test_decision_route(client, uid, make_appointment):
    _login_as(client, uid(AHMAD), "doctor")
    appt = make_appointment(status="pending")

    # Invalid decision error branch
    res = client.post(
        f"/appointments/{appt.appointment_id}/decision",
        data={"decision": "maybe"},
    )
    assert res.status_code == 302

    # Valid decision
    res = client.post(
        f"/appointments/{appt.appointment_id}/decision",
        data={"decision": "accepted"},
    )
    assert res.status_code == 302
    assert db.session.get(Appointment, appt.appointment_id).status == "accepted"


def test_frontdesk_book_route(client, uid, make_slot):
    _login_as(client, uid(DESK), "front_desk")

    # GET form
    assert client.get("/frontdesk/book").status_code == 200

    # POST error branch (missing/invalid fields)
    res = client.post("/frontdesk/book", data={
        "doctor_id": str(uid(AHMAD)),
        "date_time": "bad-date",
    })
    assert res.status_code == 302
    assert "/frontdesk/book" in res.location

    # POST happy path (new patient -> exercises temp_password branch too)
    slot = make_slot(MONDAY, 12, 0).isoformat(timespec="minutes")
    res = client.post("/frontdesk/book", data={
        "doctor_id": str(uid(AHMAD)),
        "date_time": slot,
        "type": "Consultation",
        "patient_email": "walkin@clinic.com",
        "patient_name": "Walk In",
    })
    assert res.status_code == 302
    assert "/frontdesk/book" in res.location