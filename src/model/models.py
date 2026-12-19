"""SQLAlchemy tables (the 8 core tables from the Design Document, section 6)."""
from datetime import datetime

from werkzeug.security import check_password_hash, generate_password_hash

from src.model.database import db


def _now():
    """Local, timezone-naive 'now' (appointments are stored as clinic-local time)."""
    return datetime.now()


class User(db.Model):
    """Shared login identity for every role."""
    __tablename__ = "user"

    user_id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    
    # 'patient' | 'doctor' | 'front_desk' | 'admin'
    role = db.Column(db.String(20), nullable=False)

    # 'active' | 'deactivated'
    status = db.Column(db.String(20), nullable=False, default="active")

    def set_password(self, raw):
        """Store a salted hash - never the plain password."""
        self.password_hash = generate_password_hash(raw)

    def check_password(self, raw):
        if not raw:
            return False
        return check_password_hash(self.password_hash, raw)


class Patient(db.Model):
    __tablename__ = "patient"

    patient_id = db.Column(db.Integer, db.ForeignKey("user.user_id"),
                           primary_key=True, autoincrement=False)
    name = db.Column(db.String(100), nullable=False)
    emergency_contact = db.Column(db.String(255), default="")
    insurance_info = db.Column(db.String(255), default="")

    user = db.relationship("User", backref=db.backref("patient", uselist=False))


class Doctor(db.Model):
    __tablename__ = "doctor"

    doctor_id = db.Column(db.Integer, db.ForeignKey("user.user_id"),
                          primary_key=True, autoincrement=False)
    name = db.Column(db.String(100), nullable=False)
    specialty = db.Column(db.String(100), nullable=False)
    alma_mater = db.Column(db.String(150), default="")
    # 'Available' | 'In Consultation' | 'Offline'
    live_status = db.Column(db.String(30), nullable=False, default="Available")
    consultation_fee = db.Column(db.Float, nullable=False, default=100.0)

    user = db.relationship("User", backref=db.backref("doctor", uselist=False))

    @property
    def schedule(self):
        """The doctor's (single) schedule row, or None. Convenient for templates."""
        return self.schedules[0] if self.schedules else None


class DoctorSchedule(db.Model):
    __tablename__ = "doctor_schedule"

    schedule_id = db.Column(db.Integer, primary_key=True)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctor.doctor_id"), nullable=False)
    working_hours = db.Column(db.String(50), default="")      # "09:00-17:00"
    break_times = db.Column(db.String(100), default="")       # "13:00-14:00"
    unavailable_days = db.Column(db.String(100), default="")  # "Friday,Saturday"

    doctor = db.relationship("Doctor", backref="schedules")


class Appointment(db.Model):
    __tablename__ = "appointment"
    __table_args__ = (db.Index("ix_appointment_doctor_time", "doctor_id", "date_time"),)

    appointment_id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey("patient.patient_id"), nullable=False)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctor.doctor_id"), nullable=False)
    date_time = db.Column(db.DateTime, nullable=False)
    type = db.Column(db.String(30), nullable=False, default="Consultation")
    # 'pending' | 'accepted' | 'declined' | 'cancelled' | 'completed'
    status = db.Column(db.String(20), nullable=False, default="pending")

    feedback = db.relationship("Feedback", uselist=False, back_populates="appointment")
    patient = db.relationship("Patient", backref="appointments")
    doctor = db.relationship("Doctor", backref="appointments")


class MedicalRecord(db.Model):
    __tablename__ = "medical_record"

    record_id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey("patient.patient_id"), nullable=False)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctor.doctor_id"), nullable=False)
    appointment_id = db.Column(db.Integer, db.ForeignKey("appointment.appointment_id"))
    diagnosis = db.Column(db.Text, nullable=False)
    clinical_notes = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=_now)

    patient = db.relationship("Patient", backref="records")
    doctor = db.relationship("Doctor")
    appointment = db.relationship("Appointment")


class Feedback(db.Model):
    __tablename__ = "feedback"

    feedback_id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey("patient.patient_id"), nullable=False)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctor.doctor_id"), nullable=False)
    appointment_id = db.Column(
        db.Integer, db.ForeignKey("appointment.appointment_id"), unique=True, nullable=False
    )
    rating = db.Column(db.Integer, nullable=False)  # 1 to 5
    comments = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    patient = db.relationship("Patient")
    doctor = db.relationship("Doctor")
    appointment = db.relationship("Appointment", back_populates="feedback")


class Prescription(db.Model):
    __tablename__ = "prescription"

    prescription_id = db.Column(db.Integer, primary_key=True)
    record_id = db.Column(db.Integer, db.ForeignKey("medical_record.record_id"), nullable=False)
    patient_id = db.Column(db.Integer, db.ForeignKey("patient.patient_id"), nullable=False)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctor.doctor_id"), nullable=False)
    date_issued = db.Column(db.DateTime, default=_now)
    details = db.Column(db.Text, nullable=False)

    record = db.relationship("MedicalRecord", backref="prescriptions")
    patient = db.relationship("Patient", backref="prescriptions")
    doctor = db.relationship("Doctor")


class BillingStatement(db.Model):
    __tablename__ = "billing_statement"

    bill_id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey("patient.patient_id"), nullable=False)
    appointment_id = db.Column(db.Integer, db.ForeignKey("appointment.appointment_id"))
    date = db.Column(db.DateTime, default=_now)
    amount = db.Column(db.Float, nullable=False, default=0.0)
    status = db.Column(db.String(30), nullable=False, default="Estimated")
    details = db.Column(db.Text, nullable=True)

    patient = db.relationship("Patient", backref="bills")
    appointment = db.relationship("Appointment", backref="bills")


class CarePlan(db.Model):
    _tablename_ = "care_plan"
    plan_id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey("patient.patient_id"), nullable=False)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctor.doctor_id"), nullable=False)
    title = db.Column(db.String(150), nullable=False)
    appointment_dates = db.Column(db.Text, nullable=False)   # "2026-12-18 10:00, 2026-12-25 10:00"
    notes = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(30), nullable=False, default="pending")  # pending | edited | rejected
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    patient = db.relationship("Patient")
    doctor = db.relationship("Doctor")



class AuditLog(db.Model):
    """FR-13: who viewed / modified / exported patient medical records."""
    __tablename__ = "audit_log"

    log_id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.user_id"), nullable=False)
    # 'VIEW' | 'CREATE' | 'MODIFY' | 'EXPORT'
    action = db.Column(db.String(50), nullable=False)
    # 'MedicalRecord' | 'Prescription'
    record_type = db.Column(db.String(50), nullable=False)
    record_id = db.Column(db.Integer, nullable=True)
    timestamp = db.Column(db.DateTime, default=_now)

    user = db.relationship("User")

