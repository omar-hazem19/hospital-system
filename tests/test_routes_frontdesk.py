"""Tests for the front-desk booking route: /frontdesk/book."""
import pytest

from src.model.models import Appointment, User

URL = "/frontdesk/book"
AHMAD, PATIENT, DESK, ADMIN = (
    "dr.ahmad@clinic.com", "patient@clinic.com", "desk@clinic.com", "admin@clinic.com",
)


def valid_form(uid, make_slot, **overrides):
    slot = make_slot(0, 10, 0).strftime("%Y-%m-%dT%H:%M")
    form = {
        "patient_email": "walkin@example.com",
        "patient_name": "Walk In",
        "doctor_id": str(uid(AHMAD)),
        "date_time": slot,
        "type": "Follow-up",
    }
    form.update(overrides)
    return form


def test_access_control(client, login_as, redirect_path, endpoint_url):
    assert redirect_path(client.get(URL)) == endpoint_url("auth.login")

    login_as(PATIENT)
    assert redirect_path(client.get(URL)) == endpoint_url("patient.dashboard")

    login_as(AHMAD)
    assert redirect_path(client.post(URL)) == endpoint_url("doctor.dashboard")


@pytest.mark.parametrize("email", [DESK, ADMIN])
def test_staff_can_view_form(client, login_as, email):
    login_as(email)
    resp = client.get(URL)
    assert resp.status_code == 200
    assert "Dr. Haitham Ahmad" in resp.get_data(as_text=True)


def test_new_and_existing_patient_booking(client, login_as, uid, make_slot, flashes):
    login_as(DESK)

    resp = client.post(URL, data=valid_form(uid, make_slot))
    assert resp.status_code == 302
    assert Appointment.query.count() == 1
    assert User.query.filter_by(email="walkin@example.com").one().role == "patient"
    category, msg = flashes()[0]
    assert category == "success" and "Temporary password:" in msg

    slot2 = make_slot(0, 11, 0).strftime("%Y-%m-%d %H:%M:%S")
    client.post(URL, data=valid_form(uid, make_slot, patient_email=PATIENT, date_time=slot2, type=""))
    saved = Appointment.query.filter_by(patient_id=uid(PATIENT)).one()
    assert saved.type == "Consultation"
    category, msg = flashes()[0]
    assert category == "success" and "Temporary password:" not in msg


@pytest.mark.parametrize("overrides", [
    {"doctor_id": "abc"},
    {"date_time": "not-a-date"},
    {"type": "Surgery"},
    {"patient_email": AHMAD},
])
def test_invalid_submission_flashes_danger(client, login_as, uid, make_slot, flashes, redirect_path, overrides):
    login_as(DESK)
    resp = client.post(URL, data=valid_form(uid, make_slot, **overrides))
    assert resp.status_code == 302 and redirect_path(resp) == URL
    assert flashes()[0][0] == "danger"
    assert Appointment.query.count() == 0