from src.model.database import db
from src.model.models import Appointment, DoctorSchedule, User


def test_admin_can_open_dashboard(client, login_as):
    login_as("admin@clinic.com")
    assert client.get("/admin/dashboard").status_code == 200


def test_patient_cannot_open_admin_dashboard(client, login_as, redirect_path):
    login_as("patient@clinic.com")
    resp = client.get("/admin/dashboard")
    assert resp.status_code == 302
    assert redirect_path(resp) == "/patient/dashboard"


def test_admin_creates_user(client, login_as, flashes):
    login_as("admin@clinic.com")
    client.post("/admin/users/create", data={
        "name": "New Doctor", "email": "newdoc@clinic.com",
        "password": "Secret123!", "role": "doctor", "specialty": "Neurology",
    })
    assert User.query.filter_by(email="newdoc@clinic.com").one().role == "doctor"
    assert any(cat == "success" for cat, _ in flashes())


def test_create_user_rejects_bad_role(client, login_as, flashes):
    login_as("admin@clinic.com")
    client.post("/admin/users/create", data={
        "name": "X", "email": "bad@clinic.com",
        "password": "Secret123!", "role": "superuser",
    })
    assert User.query.filter_by(email="bad@clinic.com").first() is None
    assert any(cat == "danger" for cat, _ in flashes())


def test_admin_deactivates_another_user(client, login_as, uid):
    login_as("admin@clinic.com")
    patient_id = uid("patient@clinic.com")
    client.post(f"/admin/users/{patient_id}/update",
                data={"role": "patient", "status": "deactivated"})
    assert User.query.filter_by(email="patient@clinic.com").one().status == "deactivated"


def test_admin_cannot_deactivate_self(client, login_as, flashes):
    admin_id = login_as("admin@clinic.com")
    client.post(f"/admin/users/{admin_id}/update",
                data={"role": "admin", "status": "deactivated"})
    assert User.query.filter_by(email="admin@clinic.com").one().status == "active"
    assert any(cat == "danger" for cat, _ in flashes())


def test_front_desk_can_override_schedule(client, login_as, uid):
    login_as("desk@clinic.com")
    doctor_id = uid("dr.ahmad@clinic.com")
    client.post("/admin/schedules/override", data={
        "doctor_id": str(doctor_id), "working_hours": "08:00-16:00",
        "break_times": "", "unavailable_days": "Friday",
    })
    assert DoctorSchedule.query.filter_by(doctor_id=doctor_id).one().working_hours == "08:00-16:00"


def test_patient_cannot_override_schedule(client, login_as, uid):
    login_as("patient@clinic.com")
    doctor_id = uid("dr.ahmad@clinic.com")
    client.post("/admin/schedules/override", data={
        "doctor_id": str(doctor_id), "working_hours": "08:00-16:00",
        "break_times": "", "unavailable_days": "Friday",
    })
    assert DoctorSchedule.query.filter_by(doctor_id=doctor_id).one().working_hours == "09:00-17:00"


def test_front_desk_can_cancel_appointment(client, login_as, make_appointment):
    appt = make_appointment(status="pending")
    login_as("desk@clinic.com")
    client.post(f"/admin/appointments/{appt.appointment_id}/cancel")
    assert db.session.get(Appointment, appt.appointment_id).status == "cancelled"