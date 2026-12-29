from sqlalchemy.exc import IntegrityError

from ..errors import ServiceError
from ..extensions import db, lock_for_write
from ..messages import notify
from ..models import Application
from .eligibility import unmet_criteria


def apply(student, drive, resume_id):
    # Accepting an offer at the same moment changes the placement status checked below.
    lock_for_write()
    existing = Application.query.filter_by(student_id=student.id, drive_id=drive.id).first()
    if existing:
        raise ServiceError(f"You already applied to this drive ({existing.code}).")
    unmet = unmet_criteria(student, drive)
    if unmet:
        raise ServiceError("You cannot apply. " + " ".join(unmet))
    # Looking only at the student's own list stops anyone from attaching another student's resume.
    resume = next((r for r in student.resumes if r.id == resume_id), None)
    if resume is None:
        raise ServiceError("Choose one of your uploaded resumes.")
    application = Application.from_profile(student, drive, resume)
    db.session.add(application)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        raise ServiceError("You already applied to this drive.")
    notify(student.user_id, f"Application {application.code} received", f"{drive.opening.company.name}, {drive.opening.title}.")
    db.session.commit()
    return application
