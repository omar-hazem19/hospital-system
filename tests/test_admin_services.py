import pytest

from src.model.database import db
from src.model.models import Appointment, Doctor, DoctorSchedule, Patient, User
from src.model.services import (admin_cancel_conflicting_appointment,
                                admin_create_user, admin_update_user,
                                get_audit_logs, log_audit_event)


def test_create_patient_makes_user_and_profile():
    user = admin_create_user("Layla", "layla@clinic.com", "Secret123!", "patient")
    assert user.role == "patient"
    assert Patient.query.filter_by(patient_id=user.user_id).one().name == "Layla"


def test_create_doctor_makes_profile_and_schedule():
    user = admin_create_user("Dr. Test", "drtest@clinic.com", "Secret123!",
                             "doctor", "Neurology")
    assert Doctor.query.filter_by(doctor_id=user.user_id).one().specialty == "Neurology"
    assert DoctorSchedule.query.filter_by(doctor_id=user.user_id).first() is not None


def test_create_user_rejects_duplicate_email():
    with pytest.raises(ValueError, match="already exists"):
        admin_create_user("X", "admin@clinic.com", "Secret123!", "patient")


def test_create_user_rejects_short_password():
    with pytest.raises(ValueError, match="at least 8"):
        admin_create_user("X", "short@clinic.com", "abc", "patient")


def test_create_user_rejects_unknown_role():
    with pytest.raises(ValueError, match="valid role"):
        admin_create_user("X", "role@clinic.com", "Secret123!", "superuser")


def test_update_user_deactivates_other_user(uid):
    admin_update_user(uid("patient@clinic.com"), "patient", "deactivated",
                      acting_user_id=uid("admin@clinic.com"))
    assert User.query.filter_by(email="patient@clinic.com").one().status == "deactivated"


def test_update_user_blocks_self_deactivation(uid):
    admin_id = uid("admin@clinic.com")
    with pytest.raises(ValueError, match="cannot deactivate your own"):
        admin_update_user(admin_id, "admin", "deactivated", acting_user_id=admin_id)


def test_update_unknown_user_raises(uid):
    with pytest.raises(ValueError, match="could not be found"):
        admin_update_user(99999, "patient", "active", acting_user_id=uid("admin@clinic.com"))


def test_audit_log_filter_returns_only_matching_action(uid):
    admin_id = uid("admin@clinic.com")
    log_audit_event(admin_id, "VIEW", "MedicalRecord", 1)
    log_audit_event(admin_id, "EXPORT", "MedicalRecord", 1)
    logs = get_audit_logs("VIEW")
    assert logs and all(log.action == "VIEW" for log in logs)


def test_unknown_audit_filter_returns_all(uid):
    admin_id = uid("admin@clinic.com")
    log_audit_event(admin_id, "VIEW", "MedicalRecord", 1)
    log_audit_event(admin_id, "EXPORT", "MedicalRecord", 1)
    assert len(get_audit_logs("NOT_A_REAL_ACTION")) >= 2


def test_admin_cancel_conflicting_appointment(make_appointment):
    appt = make_appointment(status="pending")
    admin_cancel_conflicting_appointment(appt.appointment_id)
    assert db.session.get(Appointment, appt.appointment_id).status == "cancelled"


def test_cannot_cancel_completed_appointment(make_appointment):
    appt = make_appointment(status="completed")
    with pytest.raises(ValueError, match="cannot be cancelled"):
        admin_cancel_conflicting_appointment(appt.appointment_id)