"""Database setup: the shared ``db`` object, table creation and seed data."""
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def init_db(app):
    """Attach SQLAlchemy to the Flask app and create any missing tables."""
    db.init_app(app)
    import model.models  # noqa: F401 - registers tables before create_all()

    with app.app_context():
        db.create_all()


def seed_data():
    """Insert demo accounts. Idempotent: does nothing if any user exists.

    Must be called inside an application context.
    """
    from model.models import Doctor, DoctorSchedule, Patient, User

    if User.query.first() is not None:
        return

    def make_user(email, password, role):
        user = User(email=email, role=role, status="active")
        user.set_password(password)
        db.session.add(user)
        db.session.flush()  # assigns user.user_id
        return user

    # Admin and front desk have no extra profile table in Phase 4.
    make_user("admin@clinic.com", "Admin123!", "admin")
    make_user("desk@clinic.com", "Desk123!", "front_desk")

    # Doctors, each with a schedule (Mon-Thu/Sun open, 30-minute slots).
    doctors = [
        ("dr.ahmad@clinic.com", "Dr. Haitham Ahmad", "Cardiology",
         "Cairo University", 150.0, "Friday,Saturday"),
        ("dr.sakr@clinic.com", "Dr. Khalid Sakr", "Dermatology",
         "Ain Shams University", 120.0, "Friday"),
    ]
    for email, name, specialty, alma_mater, fee, off_days in doctors:
        user = make_user(email, "Doctor123!", "doctor")
        db.session.add(Doctor(
            doctor_id=user.user_id, name=name, specialty=specialty,
            alma_mater=alma_mater, live_status="Available",
            consultation_fee=fee,
        ))
        db.session.add(DoctorSchedule(
            doctor_id=user.user_id,
            working_hours="09:00-17:00",
            break_times="13:00-14:00",
            unavailable_days=off_days,
        ))

    patient_user = make_user("patient@clinic.com", "Patient123!", "patient")
    db.session.add(Patient(
        patient_id=patient_user.user_id, name="Sample Patient",
        emergency_contact="", insurance_info="",
    ))

    db.session.commit()