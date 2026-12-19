"""Data access for Patient rows."""
from src.model.database import db
from src.model.models import Patient


def get_by_id(patient_id):
    return db.session.get(Patient, patient_id)


def add(patient):
    db.session.add(patient)
    return patient
