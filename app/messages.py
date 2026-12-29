# Shared by every service. The caller commits, so a message is saved only with its change.
from .extensions import db
from .models import AuditLog, Notification


def notify(user_id, subject, body):
    db.session.add(Notification(user_id=user_id, subject=subject, body=body))


def audit(actor_id, action):
    db.session.add(AuditLog(actor_id=actor_id, action=action))
