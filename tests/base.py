"""Shared unittest fixtures and MySQL bootstrap for the Hospital System suite.

The app under test is built with ``create_app("testing")``. Config points
at a dedicated *_test database (loaded from .env / TEST_DATABASE_URI), so
reset_db() can never drop tables in the real clinic_portal database.
"""
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import unquote, urlparse

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
for path in (PROJECT_ROOT, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from src.config import TestingConfig  # or TestConfig, matching src/config.py

test_uri = TestingConfig.SQLALCHEMY_DATABASE_URI
target_db = urlparse(test_uri).path.lstrip("/")
if not target_db.endswith("_test"):
    raise RuntimeError(f"Refusing to run tests against non-test DB '{target_db}'.")

parsed = urlparse(test_uri)
if parsed.scheme.startswith("mysql"):
    import pymysql

    safe_db = target_db.replace("`", "``")
    conn = pymysql.connect(
        host=parsed.hostname or "localhost",
        port=parsed.port or 3306,
        user=unquote(parsed.username or "root"),
        password=unquote(parsed.password or ""),
    )
    with conn.cursor() as cur:
        cur.execute(
            f"CREATE DATABASE IF NOT EXISTS `{safe_db}` "
            "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
        )
    conn.close()

from src.app import create_app
from src.model.database import db, seed_data
from src.model.models import (
    Appointment, Doctor, MedicalRecord, Patient, Prescription, User,
)

app = create_app("testing")

# Second guard: whatever happened above, the app must be on a *_test database.
active_db = urlparse(app.config["SQLALCHEMY_DATABASE_URI"]).path.lstrip("/")
if not active_db.endswith("_test"):
    raise RuntimeError(
        f"Refusing to run tests: app connected to '{active_db}', not a *_test database."
    )


def reset_db():
    """Rollback/close any open transaction so MySQL doesn't hang on metadata locks."""
    db.session.rollback()
    db.session.remove()
    db.drop_all()
    db.create_all()
    seed_data()


class ClinicTestCase(unittest.TestCase):

    def setUp(self):
        self.app = app
        self.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
        self.ctx = self.app.app_context()
        self.ctx.push()
        reset_db()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.rollback()
        db.session.remove()
        self.ctx.pop()

    def login(self, email, password=None):
        passwords = {
            "dr.ahmad@clinic.com": "Doctor123!",
            "dr.sakr@clinic.com": "Doctor123!",
            "patient@clinic.com": "Patient123!",
            "desk@clinic.com": "Desk123!",
            "admin@clinic.com": "Admin123!",
        }
        self.client.post(
            "/login",
            data={"email": email, "password": password or passwords[email]},
            follow_redirects=False,
        )
        return self.client

    def user_id(self, email):
        return User.query.filter_by(email=email).one().user_id

    def doctor(self, email="dr.ahmad@clinic.com"):
        return Doctor.query.filter_by(doctor_id=self.user_id(email)).one()

    def patient(self, email="patient@clinic.com"):
        return Patient.query.filter_by(patient_id=self.user_id(email)).one()

    def make_appointment(
        self,
        doctor_email="dr.ahmad@clinic.com",
        status="accepted",
        patient_email="patient@clinic.com",
    ):
        appointment = Appointment(
            patient_id=self.user_id(patient_email),
            doctor_id=self.user_id(doctor_email),
            date_time=(datetime.now() + timedelta(days=7)).replace(microsecond=0),
            type="Consultation",
            status=status,
        )
        db.session.add(appointment)
        db.session.commit()
        return appointment.appointment_id

    @staticmethod
    def visit_url(appointment_id):
        return f"/clinical/appointment/{appointment_id}/record"

    def records_for(self, appointment_id):
        return MedicalRecord.query.filter_by(appointment_id=appointment_id).all()

    def appointment_status(self, appointment_id):
        return Appointment.query.filter_by(appointment_id=appointment_id).one().status


VALID_RECORD = {
    "diagnosis": "Seasonal flu",
    "clinical_notes": "Rest and fluids",
    "prescription_details": "Paracetamol 500mg",
}

VALID_PROFILE = {
    "name": "Dr. Haitham Ahmad Updated",
    "specialty": "Neurology",
    "alma_mater": "Cairo University",
    "live_status": "Available",
}