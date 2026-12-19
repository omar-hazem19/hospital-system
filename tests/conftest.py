"""Shared pytest fixtures for the Hospital System suite.

Reuses tests/base.py, which builds the app with create_app("testing") on the
dedicated *_test database (plus reset_db), then layers pytest fixtures on top.
ClinicTestCase tests manage their own DB lifecycle and are skipped by the
autouse fixture to prevent double resets.
"""
import itertools
import unittest
from datetime import datetime, timedelta
from unittest.mock import Mock
from urllib.parse import urlparse

import pytest
from flask import url_for
from sqlalchemy.exc import SQLAlchemyError

from tests.base import app as flask_app, db, reset_db  # keep first: factory-built testing app
from src.model.models import (
    Appointment, BillingStatement, CarePlan, Doctor, DoctorSchedule, Patient, User,
)

_counter = itertools.count(1)


# --------------------------------------------------------------------------- app / db
@pytest.fixture(autouse=True)
def app(request):
    """Fresh seeded test DB for every pytest test (app comes from create_app("testing"))."""
    flask_app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
    if isinstance(request.instance, unittest.TestCase):
        yield flask_app
        return
    with flask_app.app_context():
        reset_db()
        yield flask_app
        db.session.rollback()
        db.session.remove()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def uid():
    """email -> user_id for any existing user."""
    def _uid(email):
        return User.query.filter_by(email=email).one().user_id
    return _uid


# --------------------------------------------------------------------------- http helpers
@pytest.fixture
def login_as(client):
    """Put an existing user into the session (skips the /login form)."""
    def _login(email):
        user = User.query.filter_by(email=email).one()
        with client.session_transaction() as sess:
            sess["user_id"] = user.user_id
            sess["role"] = user.role
            sess["email"] = user.email
        return user.user_id
    return _login


@pytest.fixture
def flashes(client):
    """Read (and consume) the flashed messages as a list of (category, message)."""
    def _read():
        with client.session_transaction() as sess:
            return [tuple(f) for f in sess.pop("_flashes", [])]
    return _read


@pytest.fixture
def redirect_path():
    return lambda resp: urlparse(resp.headers["Location"]).path


@pytest.fixture
def endpoint_url(app):
    def _url(endpoint, **values):
        with app.test_request_context():
            return url_for(endpoint, **values)
    return _url


# --------------------------------------------------------------------------- data factories
@pytest.fixture
def make_slot():
    """Deterministic future slot: the first `weekday` (Mon=0) strictly after today."""
    def _make(weekday=0, hour=10, minute=0, weeks_ahead=1):
        now = datetime.now()
        days = (weekday - now.weekday()) % 7 or 7
        base = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        return base + timedelta(days=days + 7 * (weeks_ahead - 1))
    return _make


@pytest.fixture
def make_appointment(uid):
    def _make(doctor="dr.ahmad@clinic.com", patient="patient@clinic.com",
              status="pending", date_time=None, appt_type="Consultation",
              bills=("Estimated",)):
        default_dt = (datetime.now() + timedelta(days=7)).replace(microsecond=0)
        appt = Appointment(
            patient_id=uid(patient),
            doctor_id=uid(doctor),
            date_time=date_time or default_dt,
            type=appt_type,
            status=status,
        )
        db.session.add(appt)
        db.session.flush()
        for bill_status in bills:
            db.session.add(BillingStatement(
                patient_id=appt.patient_id,
                appointment_id=appt.appointment_id,
                amount=100.0,
                status=bill_status,
            ))
        db.session.commit()
        return appt
    return _make


@pytest.fixture
def make_doctor():
    """Returns the new doctor's id. schedule=None -> doctor with no schedule row."""
    def _make(name="Dr. Test", specialty="General Practice", fee=100.0,
              schedule=("09:00-17:00", "13:00-14:00", "Friday,Saturday")):
        user = User(email=f"doctor{next(_counter)}@test.example", role="doctor", status="active")
        user.set_password("Doctor123!")
        db.session.add(user)
        db.session.flush()
        db.session.add(Doctor(
            doctor_id=user.user_id,
            name=name,
            specialty=specialty,
            alma_mater="",
            live_status="Available",
            consultation_fee=fee,
        ))
        if schedule is not None:
            hours, breaks, days = schedule
            db.session.add(DoctorSchedule(
                doctor_id=user.user_id,
                working_hours=hours,
                break_times=breaks,
                unavailable_days=days,
            ))
        db.session.commit()
        return user.user_id
    return _make


@pytest.fixture
def make_patient():
    """Returns the new patient's EMAIL (use uid(email) for the id)."""
    def _make(name="Other Patient"):
        email = f"patient{next(_counter)}@test.example"
        user = User(email=email, role="patient", status="active")
        user.set_password("Patient123!")
        db.session.add(user)
        db.session.flush()
        db.session.add(Patient(
            patient_id=user.user_id,
            name=name,
            emergency_contact="",
            insurance_info="",
        ))
        db.session.commit()
        return email
    return _make


@pytest.fixture
def make_care_plan(uid, make_slot):
    def _make(doctor="dr.ahmad@clinic.com", patient="patient@clinic.com",
              title="Physio plan", dates=None,
              notes=None, status="pending", created_at=None):
        if dates is None:
            s1 = make_slot(0, 10, 0, weeks_ahead=1).strftime("%Y-%m-%d %H:%M")
            s2 = make_slot(0, 10, 0, weeks_ahead=2).strftime("%Y-%m-%d %H:%M")
            dates = f"{s1}, {s2}"
        plan = CarePlan(
            patient_id=uid(patient),
            doctor_id=uid(doctor),
            title=title,
            appointment_dates=dates,
            notes=notes,
            status=status,
        )
        if created_at is not None:
            plan.created_at = created_at
        db.session.add(plan)
        db.session.commit()
        return plan
    return _make


# --------------------------------------------------------------------------- failure injection
@pytest.fixture
def fail_commit(monkeypatch):
    """Call AFTER arranging data. Next commit raises SQLAlchemyError; returns the rollback mock."""
    def _arm():
        monkeypatch.setattr(db.session, "commit", Mock(side_effect=SQLAlchemyError("boom")))
        rb = Mock()
        monkeypatch.setattr(db.session, "rollback", rb)
        return rb
    return _arm