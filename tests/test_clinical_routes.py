"""Controller-level tests for clinical records and doctor profile routes."""
import unittest

from tests.base import ClinicTestCase, VALID_RECORD, VALID_PROFILE, db, Prescription
from tests.base import ClinicTestCase, VALID_RECORD, VALID_PROFILE, db, Prescription


class ClinicalRoutesTest(ClinicTestCase):

    def test_anonymous_user_is_redirected_to_login(self):
        appointment_id = self.make_appointment()
        response = self.client.get(self.visit_url(appointment_id))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])

    def test_patient_cannot_open_clinical_page(self):
        appointment_id = self.make_appointment()
        response = self.login("patient@clinic.com").get(self.visit_url(appointment_id))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/patient/dashboard", response.headers["Location"])

    def test_front_desk_cannot_open_clinical_page(self):
        appointment_id = self.make_appointment()
        response = self.login("desk@clinic.com").get(self.visit_url(appointment_id))
        self.assertEqual(response.status_code, 302)

    def test_doctor_opens_own_appointment(self):
        appointment_id = self.make_appointment()
        response = self.login("dr.ahmad@clinic.com").get(self.visit_url(appointment_id))
        self.assertEqual(response.status_code, 200)
        self.assertIn("Sample Patient", response.get_data(as_text=True))

    def test_doctor_cannot_open_another_doctors_appointment(self):
        appointment_id = self.make_appointment(doctor_email="dr.sakr@clinic.com")
        response = self.login("dr.ahmad@clinic.com").get(self.visit_url(appointment_id))
        self.assertEqual(response.status_code, 302)
        self.assertNotIn('name="diagnosis"', response.get_data(as_text=True))

    def test_unknown_appointment_redirects_to_doctor_dashboard(self):
        response = self.login("dr.ahmad@clinic.com").get(self.visit_url(9999))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/doctor/dashboard", response.headers["Location"])

    def test_valid_post_saves_record_and_redirects(self):
        appointment_id = self.make_appointment()
        response = self.login("dr.ahmad@clinic.com").post(
            self.visit_url(appointment_id), data=VALID_RECORD
        )
        self.assertEqual(response.status_code, 302)
        records = self.records_for(appointment_id)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].diagnosis, VALID_RECORD["diagnosis"])
        self.assertEqual(records[0].clinical_notes, VALID_RECORD["clinical_notes"])

    def test_valid_post_creates_prescription(self):
        appointment_id = self.make_appointment()
        self.login("dr.ahmad@clinic.com").post(
            self.visit_url(appointment_id), data=VALID_RECORD
        )
        record = self.records_for(appointment_id)[0]
        prescription = Prescription.query.filter_by(
            record_id=record.record_id
        ).one()
        self.assertIn("Paracetamol", prescription.details)

    def test_post_without_prescription_still_saves_record(self):
        appointment_id = self.make_appointment()
        data = dict(VALID_RECORD, prescription_details="")
        response = self.login("dr.ahmad@clinic.com").post(
            self.visit_url(appointment_id), data=data
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(len(self.records_for(appointment_id)), 1)
        self.assertEqual(Prescription.query.count(), 0)

    def test_visit_marks_appointment_completed(self):
        appointment_id = self.make_appointment()
        self.login("dr.ahmad@clinic.com").post(
            self.visit_url(appointment_id), data=VALID_RECORD
        )
        self.assertEqual(self.appointment_status(appointment_id), "completed")

    def test_post_by_patient_is_blocked(self):
        appointment_id = self.make_appointment()
        response = self.login("patient@clinic.com").post(
            self.visit_url(appointment_id), data=VALID_RECORD
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.records_for(appointment_id), [])

    def test_post_by_other_doctor_is_blocked(self):
        appointment_id = self.make_appointment(doctor_email="dr.sakr@clinic.com")
        self.login("dr.ahmad@clinic.com").post(
            self.visit_url(appointment_id), data=VALID_RECORD
        )
        self.assertEqual(self.records_for(appointment_id), [])

    def test_doctor_updates_profile(self):
        response = self.login("dr.ahmad@clinic.com").post(
            "/doctor/profile", data=VALID_PROFILE
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.doctor().name, VALID_PROFILE["name"])

    def test_patient_cannot_update_doctor_profile(self):
        response = self.login("patient@clinic.com").post(
            "/doctor/profile", data=VALID_PROFILE
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.doctor().name, "Dr. Haitham Ahmad")

    def test_anonymous_cannot_update_doctor_profile(self):
        response = self.client.post("/doctor/profile", data=VALID_PROFILE)
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])


if __name__ == "__main__":
    unittest.main()
