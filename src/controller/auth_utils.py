"""Helpers shared by all controllers."""
from functools import wraps

from flask import flash, redirect, session, url_for
from werkzeug.routing import BuildError


def login_required(roles=None):
    """Protect a route. Use: @login_required(roles=["patient"]).
    Not signed in, or wrong role -> flash a message and go to the login page."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not session.get("user_id"):
                flash("Please sign in to continue.", "danger")
                return redirect(url_for("auth.login"))
            if roles is not None and session.get("role") not in roles:
                flash("You do not have permission to open that page.", "danger")
                return redirect(url_for("auth.login"))
            return view(*args, **kwargs)
        return wrapped

    # Also allow @login_required with no brackets.
    if callable(roles):
        view, roles = roles, None
        return decorator(view)
    if isinstance(roles, str):
        roles = (roles,)
    return decorator


def first_error(error):
    """Turn a Pydantic ValidationError into ONE friendly sentence (NFR-06)."""
    if not hasattr(error, "errors"):
        return str(error)
    err = error.errors()[0]
    field = str(err["loc"][-1]) if err["loc"] else "input"
    label = field.replace("_", " ")
    if field == "email":
        return "Please enter a valid email address."
    if err["type"] in ("missing", "string_too_short"):
        return f"Please fill in the {label} field."
    if err["msg"].startswith("Value error, "):          # our own validator messages
        return err["msg"][len("Value error, "):]
    return f"Please check the {label} field."


def safe_url(endpoint, **values):
    """url_for that returns '#' instead of crashing when a teammate's route
    does not exist yet (their blueprint is still an empty stub)."""
    try:
        return url_for(endpoint, **values)
    except BuildError:
        return "#"