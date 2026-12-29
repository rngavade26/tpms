from ..errors import ServiceError
from ..extensions import db, lock_for_write
from ..messages import audit, notify


def review_student(tpo, profile, version, approve, reason=""):
    lock_for_write()
    if profile.status != "SUBMITTED":
        raise ServiceError("This profile is not waiting for verification.")
    if version != profile.version:
        raise ServiceError("The student changed this profile after you opened the page. Check the new values.")
    if not approve and not reason.strip():
        raise ServiceError("Give a reason for rejecting the profile.")
    profile.status = "VERIFIED" if approve else "REJECTED"
    profile.reject_reason = None if approve else reason.strip()[:300]
    body = "Your profile is verified. You can apply to drives." if approve else f"Reason: {profile.reject_reason}"
    notify(profile.user_id, f"Profile {profile.status.lower()}", body)
    audit(tpo.id, f"Student {profile.roll_no} {profile.status}")
    db.session.commit()


def review_company(tpo, company, approve):
    if company.status != "PENDING":
        raise ServiceError("This company is not waiting for approval.")
    company.status = "APPROVED" if approve else "REJECTED"
    for recruiter in company.recruiters:
        if approve:
            recruiter.status = "ACTIVE"
        notify(recruiter.id, f"Company {company.status.lower()}", f"{company.name} was {company.status.lower()} by the placement cell.")
    audit(tpo.id, f"Company {company.name} {company.status}")
    db.session.commit()
