"""Data access for AuditLog rows."""
from sqlalchemy.orm import joinedload

from src.model.database import db
from src.model.models import AuditLog


def add(entry):
    db.session.add(entry)
    return entry


def list_recent(action=None, limit=200):
    """Newest first, optionally only one action, capped at ``limit`` rows."""
    q = AuditLog.query.options(joinedload(AuditLog.user))
    if action:
        q = q.filter(AuditLog.action == action)
    return q.order_by(AuditLog.timestamp.desc(), AuditLog.log_id.desc()).limit(limit).all()
