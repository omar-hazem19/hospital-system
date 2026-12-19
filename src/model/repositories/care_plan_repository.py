"""Data access for CarePlan rows."""
from src.model.database import db
from src.model.models import CarePlan


def get_by_id(plan_id):
    return db.session.get(CarePlan, plan_id)


def list_for_patient(patient_id):
    return (db.session.query(CarePlan).filter_by(patient_id=patient_id)
            .order_by(CarePlan.created_at.desc()).all())


def list_for_doctor(doctor_id):
    return (db.session.query(CarePlan).filter_by(doctor_id=doctor_id)
            .order_by(CarePlan.created_at.desc()).all())


def add(plan):
    db.session.add(plan)
    return plan
