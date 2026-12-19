from tests.helpers import login_session
from tests.test_services_patient import _seed_billing_and_appointments


def test_billing_detail_route_renders_statement(client, app):
    p1, _, _, _, bill = _seed_billing_and_appointments()
    login_session(client, p1.patient_id, "patient")

    res = client.get(f"/patient/billing/{bill.bill_id}")
    assert res.status_code == 200
    assert b"Billing Statement #" in res.data
    assert b"Dr. House" in res.data
    assert b"100.00" in res.data


def test_billing_detail_route_blocks_other_patient(client, app):
    _, p2, _, _, bill = _seed_billing_and_appointments()
    login_session(client, p2.patient_id, "patient")

    res = client.get(f"/patient/billing/{bill.bill_id}", follow_redirects=True)
    assert res.status_code == 200
    assert b"Billing statement not found" in res.data


def test_submit_feedback_route_validates_and_saves(client, app):
    p1, _, completed_appt, _, _ = _seed_billing_and_appointments()
    login_session(client, p1.patient_id, "patient")

    bad = client.post(
        f"/patient/appointments/{completed_appt.appointment_id}/feedback",
        data={"rating": "6", "comments": "Too high"},
        follow_redirects=True,
    )
    assert b"Rating: Must be at most 5." in bad.data

    good = client.post(
        f"/patient/appointments/{completed_appt.appointment_id}/feedback",
        data={"rating": "4", "comments": "Smooth visit"},
        follow_redirects=True,
    )
    assert b"Thank you! Your feedback has been submitted." in good.data
    assert b"4/5" in good.data
