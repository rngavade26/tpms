from ..errors import ServiceError
from ..extensions import db
from ..models import AuditLog, Notification


def review_student(tpo, profile, approve, reason=""):
    if profile.status != "SUBMITTED":
        raise ServiceError("This profile is not waiting for verification.")
    if not approve and not reason.strip():
        raise ServiceError("Give a reason for rejecting the profile.")
    profile.status = "VERIFIED" if approve else "REJECTED"
    profile.reject_reason = None if approve else reason.strip()[:300]
    body = "Your profile is verified. You can apply to drives." if approve else f"Reason: {profile.reject_reason}"
    db.session.add(Notification(user_id=profile.user_id, subject=f"Profile {profile.status.lower()}", body=body))
    db.session.add(AuditLog(actor_id=tpo.id, action=f"Student {profile.roll_no} {profile.status}"))
    db.session.commit()


def review_company(tpo, company, approve):
    if company.status != "PENDING":
        raise ServiceError("This company is not waiting for approval.")
    company.status = "APPROVED" if approve else "REJECTED"
    for recruiter in company.recruiters:
        if approve:
            recruiter.status = "ACTIVE"
        db.session.add(Notification(user_id=recruiter.id, subject=f"Company {company.status.lower()}",
                                    body=f"{company.name} was {company.status.lower()} by the placement cell."))
    db.session.add(AuditLog(actor_id=tpo.id, action=f"Company {company.name} {company.status}"))
    db.session.commit()
