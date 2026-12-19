"""Data access for MedicalRecord and Prescription rows."""
from src.model.database import db
from src.model.models import MedicalRecord, Prescription


def list_records_for_patient(patient_id):
    return (MedicalRecord.query.filter_by(patient_id=patient_id)
            .order_by(MedicalRecord.created_at.desc()).all())


def list_prescriptions_for_patient(patient_id):
    return (Prescription.query.filter_by(patient_id=patient_id)
            .order_by(Prescription.date_issued.desc()).all())


def add_record(record):
    """Add the record and flush so ``record_id`` is available for its prescription."""
    db.session.add(record)
    db.session.flush()
    return record


def add_prescription(prescription):
    db.session.add(prescription)
    return prescription
