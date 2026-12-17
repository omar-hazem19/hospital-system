from datetime import datetime


def login_session(client, user_id, role="patient", last_activity=None):
    """Seed a logged-in Flask session for route tests."""
    with client.session_transaction() as sess:
        sess["user_id"] = user_id
        sess["role"] = role
        sess["email"] = f"user{user_id}@test.com"
        sess["last_activity"] = (
            last_activity if last_activity is not None else datetime.utcnow().timestamp()
        )
