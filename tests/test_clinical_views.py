"""Template-level tests for clinical notes, doctor workspace and public pages."""
import unittest

from tests.base import ClinicTestCase, VALID_RECORD


class ClinicalViewsTest(ClinicTestCase):

    def test_clinical_note_form_fields(self):
        appointment_id = self.make_appointment()
        html = self.login("dr.ahmad@clinic.com").get(
            self.visit_url(appointment_id)
        ).get_data(as_text=True)

        self.assertIn('name="diagnosis"', html)
        self.assertIn('name="clinical_notes"', html)
        self.assertIn('name="prescription_details"', html)
        self.assertIn('type="submit"', html)
        self.assertIn('method="post"', html.lower())

    def test_clinical_note_shows_patient_chart_info(self):
        appointment_id = self.make_appointment()
        html = self.login("dr.ahmad@clinic.com").get(
            self.visit_url(appointment_id)
        ).get_data(as_text=True)

        self.assertIn("Sample Patient", html)
        self.assertIn("Consultation", html)

    def test_clinical_note_shows_previous_diagnosis_in_chart(self):
        first = self.make_appointment()
        doctor = self.login("dr.ahmad@clinic.com")

        doctor.post(self.visit_url(first), data=VALID_RECORD)

        second = self.make_appointment()
        html = doctor.get(self.visit_url(second)).get_data(as_text=True)

        self.assertIn(VALID_RECORD["diagnosis"], html)

    def test_workspace_profile_section(self):
        html = self.login("dr.ahmad@clinic.com").get(
            "/doctor/dashboard"
        ).get_data(as_text=True)

        self.assertIn("Dr. Haitham Ahmad", html)
        self.assertIn("Cardiology", html)
        self.assertIn('name="specialty"', html)
        self.assertIn('name="alma_mater"', html)

    def test_workspace_live_status_section(self):
        html = self.login("dr.ahmad@clinic.com").get(
            "/doctor/dashboard"
        ).get_data(as_text=True)

        for status in ("Available", "In Consultation", "Offline"):
            self.assertIn(status, html)

        self.assertIn('name="live_status"', html)

    def test_workspace_links_to_clinical_page(self):
        appointment_id = self.make_appointment()
        html = self.login("dr.ahmad@clinic.com").get(
            "/doctor/dashboard"
        ).get_data(as_text=True)

        self.assertIn(self.visit_url(appointment_id), html)

    def test_error_banner_is_shown_for_invalid_record(self):
        appointment_id = self.make_appointment()
        data = dict(VALID_RECORD, diagnosis="")

        response = self.login("dr.ahmad@clinic.com").post(
            self.visit_url(appointment_id),
            data=data,
            follow_redirects=True
        )

        html = response.get_data(as_text=True)
        self.assertIn("alert-danger", html)
        self.assertIn("Close", html)

    def test_help_page_still_has_faq(self):
        html = self.client.get("/help").get_data(as_text=True).lower()

        self.assertIn("how do i register", html)
        self.assertIn("book an appointment", html)

    def test_about_page_loads(self):
        response = self.client.get("/about")

        self.assertEqual(response.status_code, 200)
        self.assertIn("About the clinic", response.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
