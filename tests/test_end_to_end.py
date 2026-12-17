"""End-to-end flows using the same HTTP routes as the browser interface."""
import unittest

from tests.base import ClinicTestCase, VALID_RECORD


class EndToEndTest(ClinicTestCase):

    def test_visit_appears_on_patient_dashboard(self):
        appointment_id = self.make_appointment()

        doctor = self.login("dr.ahmad@clinic.com")

        self.assertEqual(
            doctor.get(self.visit_url(appointment_id)).status_code,
            200
        )

        response = doctor.post(
            self.visit_url(appointment_id),
            data=VALID_RECORD,
            follow_redirects=True
        )

        self.assertEqual(response.status_code, 200)

        patient = self.login("patient@clinic.com")
        html = patient.get(
            "/patient/dashboard"
        ).get_data(as_text=True)

        self.assertIn(VALID_RECORD["diagnosis"], html)
        self.assertIn(VALID_RECORD["clinical_notes"], html)
        self.assertIn("Paracetamol", html)
        self.assertIn("Dr. Haitham Ahmad", html)
        self.assertIn("status-completed", html)

    def test_new_patient_full_journey(self):
        client = self.client

        response = client.post(
            "/register",
            data={
                "name": "Mona Ali",
                "email": "mona@example.com",
                "password": "Test1234"
            }
        )

        self.assertEqual(response.status_code, 302)

        client.post(
            "/login",
            data={
                "email": "mona@example.com",
                "password": "Test1234"
            }
        )

        self.assertIn(
            "No medical records yet",
            client.get("/patient/dashboard").get_data(as_text=True)
        )

        appointment_id = self.make_appointment(
            patient_email="mona@example.com"
        )

        doctor = self.app.test_client()

        doctor.post(
            "/login",
            data={
                "email": "dr.ahmad@clinic.com",
                "password": "Doctor123!"
            }
        )

        doctor.post(
            self.visit_url(appointment_id),
            data=VALID_RECORD
        )

        html = client.get(
            "/patient/dashboard"
        ).get_data(as_text=True)

        self.assertIn(VALID_RECORD["diagnosis"], html)
        self.assertIn("Dr. Haitham Ahmad", html)

    def test_doctor_edits_profile_and_sees_it_in_workspace(self):
        doctor = self.login("dr.ahmad@clinic.com")

        doctor.post(
            "/doctor/profile",
            data={
                "name": "Dr. Haitham Updated",
                "specialty": "Neurology",
                "alma_mater": "AUC",
                "live_status": "Available",
            }
        )

        html = doctor.get(
            "/doctor/dashboard"
        ).get_data(as_text=True)

        self.assertIn("Dr. Haitham Updated", html)

    def test_doctor_changes_live_status(self):
        doctor = self.login("dr.ahmad@clinic.com")

        response = doctor.post(
            "/doctor/profile",
            data={
                "name": "Dr. Haitham Ahmad",
                "specialty": "Cardiology",
                "alma_mater": "Cairo University",
                "live_status": "In Consultation",
            }
        )

        self.assertEqual(response.status_code, 302)

        self.assertEqual(
            self.doctor().live_status,
            "In Consultation"
        )

    def test_logout_blocks_further_access(self):
        appointment_id = self.make_appointment()

        doctor = self.login("dr.ahmad@clinic.com")
        doctor.get("/logout")

        response = doctor.get(self.visit_url(appointment_id))

        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])

    def test_patients_only_see_their_own_records(self):
        from src.model.services import register_patient, save_clinical_record

        other = register_patient(
            "Other Person",
            "other@example.com",
            "Test1234"
        )

        appointment_id = self.make_appointment()

        save_clinical_record(
            appointment_id,
            self.user_id("dr.ahmad@clinic.com"),
            VALID_RECORD["diagnosis"],
            VALID_RECORD["clinical_notes"],
            VALID_RECORD["prescription_details"],
        )

        self.login("other@example.com", "Test1234")

        html = self.client.get(
            "/patient/dashboard"
        ).get_data(as_text=True)

        self.assertNotIn(VALID_RECORD["diagnosis"], html)
        self.assertIsNotNone(other.user_id)


if __name__ == "__main__":
    unittest.main()