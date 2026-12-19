"""Data access for Doctor and DoctorSchedule rows."""
from src.model.database import db
from src.model.models import Doctor, DoctorSchedule


def get_by_id(doctor_id, lock=False):
    """Return the doctor or None. ``lock=True`` takes a row lock (SELECT ... FOR UPDATE)
    so bookings for the same doctor are processed one after the other."""
    query = Doctor.query.filter_by(doctor_id=doctor_id)
    if lock:
        query = query.with_for_update()
    return query.first()


def search(specialty=None, query=None):
    """Doctors ordered by name, optionally filtered by specialty and/or a name/specialty term."""
    q = Doctor.query
    if specialty:
        q = q.filter(Doctor.specialty.ilike(f"%{specialty}%"))
    if query:
        term = f"%{query}%"
        q = q.filter(db.or_(Doctor.name.ilike(term), Doctor.specialty.ilike(term)))
    return q.order_by(Doctor.name).all()


def add(doctor):
    """Add the doctor and flush so its schedule row can reference it."""
    db.session.add(doctor)
    db.session.flush()
    return doctor


def get_schedule(doctor_id):
    return DoctorSchedule.query.filter_by(doctor_id=doctor_id).first()


def add_schedule(schedule):
    db.session.add(schedule)
    return schedule
