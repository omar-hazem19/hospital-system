"""Shared unittest fixtures for the Hospital System test suite.

The tests use an isolated in-memory SQLite database and the demo accounts
created by src/model/database.py. No local MySQL server is required.
"""
import os
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

# Set this before importing app: app.py initializes SQLAlchemy immediately.
os.environ["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
os.environ.setdefault("SECRET_KEY", "test-only-secret")

from src.app import app
from src.model.database import db, seed_data
from src.model.models import (
    Appointment, Doctor, MedicalRecord, Patient, Prescription, User,
)

def reset_db():
    """Rollback/close any open transaction before recreating MySQL tables."""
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
        user = User.query.filter_by(email=email).one()
        return user.user_id

    def doctor(self, email="dr.ahmad@clinic.com"):
        return Doctor.query.filter_by(
            doctor_id=self.user_id(email)
        ).one()

    def patient(self, email="patient@clinic.com"):
        return Patient.query.filter_by(
            patient_id=self.user_id(email)
        ).one()

    def make_appointment(
        self,
        doctor_email="dr.ahmad@clinic.com",
        status="accepted",
        patient_email="patient@clinic.com",
    ):
        appointment = Appointment(
            patient_id=self.user_id(patient_email),
            doctor_id=self.user_id(doctor_email),
            date_time=datetime.now() + timedelta(days=7),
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
        return MedicalRecord.query.filter_by(
            appointment_id=appointment_id
        ).all()

    def appointment_status(self, appointment_id):
        return Appointment.query.filter_by(
            appointment_id=appointment_id
        ).one().status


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