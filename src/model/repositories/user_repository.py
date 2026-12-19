"""Data access for User rows."""
from src.model.database import db
from src.model.models import User


def get_by_id(user_id):
    return db.session.get(User, user_id)


def get_by_email(email):
    return User.query.filter_by(email=email).first()


def list_all():
    return User.query.order_by(User.user_id).all()


def add(user):
    """Add the user and flush so ``user.user_id`` is available to the caller."""
    db.session.add(user)
    db.session.flush()
    return user
