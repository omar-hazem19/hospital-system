from datetime import datetime, timedelta

from tests.helpers import login_session


def test_session_expires_after_inactivity_timeout(client, app):
    timeout_mins = app.config.get("SESSION_TIMEOUT_MINUTES", 15)
    expired_time = (datetime.utcnow() - timedelta(minutes=timeout_mins + 1)).timestamp()
    login_session(client, user_id=1, role="patient", last_activity=expired_time)

    res = client.get("/patient/dashboard", follow_redirects=False)
    assert res.status_code == 302
    assert "/login" in res.headers["Location"]

    with client.session_transaction() as sess:
        assert "user_id" not in sess

    redirected = client.get("/login")
    assert b"Your session expired due to inactivity" in redirected.data


def test_active_session_stays_logged_in_and_refreshes_timestamp(client):
    recent_time = (datetime.utcnow() - timedelta(minutes=2)).timestamp()
    login_session(client, user_id=1, role="patient", last_activity=recent_time)

    client.get("/patient/dashboard")

    with client.session_transaction() as sess:
        assert sess.get("user_id") == 1
        assert sess["last_activity"] > recent_time
