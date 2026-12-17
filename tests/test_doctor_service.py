"""Service- and schema-level tests for doctor profiles and clinical records."""
import unittest

from pydantic import ValidationError

from tests.base import ClinicTestCase, db, MedicalRecord, Prescription

from src.model.schemas import DoctorProfileSchema, ClinicalRecordSchema

from src.model.services import (
    get_appointment_for_doctor,
    get_patient_chart,
    save_clinical_record,
    update_doctor_profile,
)


def record_data(**overrides):
    values = {
        "diagnosis": "Seasonal flu",
        "clinical_notes": "Rest and fluids",
        "prescription_details": "Paracetamol 500mg",
    }

    values.update(overrides)

    return ClinicalRecordSchema(**values)


class DoctorSchemaTest(ClinicTestCase):

    def test_profile_schema_accepts_valid_data(self):
        data = DoctorProfileSchema(
            name="Dr. A",
            specialty="Cardiology",
            alma_mater="Cairo University",
            live_status="Available",
        )

        self.assertEqual(data.specialty, "Cardiology")

    def test_profile_schema_rejects_empty_name_and_specialty(self):
        with self.assertRaises(ValidationError):
            DoctorProfileSchema(
                name="",
                specialty="Cardiology",
                alma_mater="X",
                live_status="Available"
            )

        with self.assertRaises(ValidationError):
            DoctorProfileSchema(
                name="Dr. A",
                specialty="",
                alma_mater="X",
                live_status="Available"
            )

    def test_record_schema_rejects_empty_diagnosis(self):
        with self.assertRaises(ValidationError):
            record_data(diagnosis="")

        with self.assertRaises(ValidationError):
            record_data(diagnosis="   ")

    def test_record_schema_prescription_is_optional(self):
        data = ClinicalRecordSchema(
            diagnosis="Cold",
            clinical_notes="Rest"
        )

        self.assertIsNone(data.prescription_details)

    def test_record_schema_trims_spaces(self):
        self.assertEqual(
            record_data(diagnosis="  Flu  ").diagnosis,
            "Flu"
        )


class UpdateDoctorProfileTest(ClinicTestCase):

    def test_updates_fields(self):
        doctor_id = self.user_id("dr.ahmad@clinic.com")

        update_doctor_profile(
            doctor_id,
            "Dr. H. Ahmad",
            "Neurology",
            "AUC",
            "Available"
        )

        doctor = self.doctor()

        self.assertEqual(
            (doctor.name, doctor.specialty, doctor.alma_mater),
            ("Dr. H. Ahmad", "Neurology", "AUC")
        )

    def test_other_doctor_is_not_changed(self):
        update_doctor_profile(
            self.user_id("dr.ahmad@clinic.com"),
            "Changed",
            "Neurology",
            "AUC",
            "Available"
        )

        self.assertEqual(
            self.doctor("dr.sakr@clinic.com").name,
            "Dr. Khalid Sakr"
        )

    def test_unknown_doctor_raises_value_error(self):
        with self.assertRaises(ValueError):
            update_doctor_profile(
                9999,
                "X",
                "Y",
                "Z",
                "Available"
            )


class ClinicalServiceTest(ClinicTestCase):

    def test_returns_own_appointment(self):
        appointment_id = self.make_appointment()

        appointment = get_appointment_for_doctor(
            appointment_id,
            self.user_id("dr.ahmad@clinic.com")
        )

        self.assertEqual(
            appointment.appointment_id,
            appointment_id
        )

    def test_other_doctors_appointment_raises(self):
        appointment_id = self.make_appointment(
            doctor_email="dr.sakr@clinic.com"
        )

        with self.assertRaises(ValueError):
            get_appointment_for_doctor(
                appointment_id,
                self.user_id("dr.ahmad@clinic.com")
            )

    def test_unknown_appointment_raises(self):
        with self.assertRaises(ValueError):
            get_appointment_for_doctor(
                9999,
                self.user_id("dr.ahmad@clinic.com")
            )

    def test_creates_record_and_prescription(self):
        appointment_id = self.make_appointment()
        doctor_id = self.user_id("dr.ahmad@clinic.com")

        record = save_clinical_record(
            appointment_id,
            doctor_id,
            "Seasonal flu",
            "Rest and fluids",
            "Paracetamol 500mg"
        )

        self.assertEqual(record.diagnosis, "Seasonal flu")
        self.assertEqual(record.appointment_id, appointment_id)
        self.assertEqual(record.doctor_id, doctor_id)
        self.assertEqual(
            record.patient_id,
            self.user_id("patient@clinic.com")
        )

        prescription = Prescription.query.filter_by(
            record_id=record.record_id
        ).one()

        self.assertEqual(
            prescription.details,
            "Paracetamol 500mg"
        )

    def test_no_prescription_when_details_empty(self):
        appointment_id = self.make_appointment()

        save_clinical_record(
            appointment_id,
            self.user_id("dr.ahmad@clinic.com"),
            "Cold",
            "Rest",
            ""
        )

        self.assertEqual(Prescription.query.count(), 0)

    def test_marks_appointment_completed(self):
        appointment_id = self.make_appointment()

        save_clinical_record(
            appointment_id,
            self.user_id("dr.ahmad@clinic.com"),
            "Cold",
            "Rest",
            None
        )

        self.assertEqual(
            self.appointment_status(appointment_id),
            "completed"
        )

    def test_only_accepted_appointments_allowed(self):
        doctor_id = self.user_id("dr.ahmad@clinic.com")

        for status in ("pending", "declined", "cancelled", "completed"):
            with self.subTest(status=status):
                appointment_id = self.make_appointment(status=status)

                with self.assertRaises(ValueError):
                    save_clinical_record(
                        appointment_id,
                        doctor_id,
                        "Cold",
                        "Rest",
                        None
                    )

                self.assertEqual(
                    self.records_for(appointment_id),
                    []
                )

                self.assertEqual(
                    self.appointment_status(appointment_id),
                    status
                )

    def test_wrong_doctor_raises(self):
        appointment_id = self.make_appointment(
            doctor_email="dr.sakr@clinic.com"
        )

        with self.assertRaises(ValueError):
            save_clinical_record(
                appointment_id,
                self.user_id("dr.ahmad@clinic.com"),
                "Cold",
                "Rest",
                None
            )

        self.assertEqual(MedicalRecord.query.count(), 0)

    def test_second_save_for_same_appointment_raises(self):
        appointment_id = self.make_appointment()
        doctor_id = self.user_id("dr.ahmad@clinic.com")

        save_clinical_record(
            appointment_id,
            doctor_id,
            "Cold",
            "Rest",
            None
        )

        with self.assertRaises(ValueError):
            save_clinical_record(
                appointment_id,
                doctor_id,
                "Cold",
                "Rest",
                None
            )

        self.assertEqual(
            len(self.records_for(appointment_id)),
            1
        )

    def test_empty_chart_for_new_patient(self):
        chart = get_patient_chart(
            self.user_id("patient@clinic.com")
        )

        self.assertEqual(
            chart["patient"].name,
            "Sample Patient"
        )

        self.assertEqual(chart["records"], [])
        self.assertEqual(chart["prescriptions"], [])

    def test_chart_contains_saved_visit(self):
        appointment_id = self.make_appointment()

        save_clinical_record(
            appointment_id,
            self.user_id("dr.ahmad@clinic.com"),
            "Seasonal flu",
            "Rest and fluids",
            "Paracetamol 500mg"
        )

        chart = get_patient_chart(
            self.user_id("patient@clinic.com")
        )

        self.assertEqual(len(chart["records"]), 1)

        self.assertEqual(
            chart["records"][0].diagnosis,
            "Seasonal flu"
        )

        self.assertEqual(len(chart["prescriptions"]), 1)

    def test_chart_only_has_this_patients_data(self):
        from src.model.services import register_patient

        register_patient(
            "Other Patient",
            "other@example.com",
            "Test1234"
        )

        appointment_id = self.make_appointment()

        save_clinical_record(
            appointment_id,
            self.user_id("dr.ahmad@clinic.com"),
            "Seasonal flu",
            "Rest and fluids",
            None
        )

        chart = get_patient_chart(
            self.user_id("other@example.com")
        )

        self.assertEqual(chart["records"], [])

    def test_unknown_patient_raises(self):
        with self.assertRaises(ValueError):
            get_patient_chart(9999)


if __name__ == "__main__":
    unittest.main()