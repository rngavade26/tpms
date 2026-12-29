from sqlalchemy.exc import IntegrityError

from ..errors import ServiceError
from ..extensions import db
from ..models import Application, Notification, Resume
from .eligibility import unmet_criteria


def apply(student, drive, resume_id):
    existing = Application.query.filter_by(student_id=student.id, drive_id=drive.id).first()
    if existing:
        raise ServiceError(f"You already applied to this drive ({existing.code}).")
    unmet = unmet_criteria(student, drive)
    if unmet:
        raise ServiceError("You cannot apply. " + " ".join(unmet))
    # Filtering by student stops anyone from attaching another student's resume.
    resume = Resume.query.filter_by(id=resume_id, student_id=student.id).first()
    if resume is None:
        raise ServiceError("Choose one of your uploaded resumes.")
    application = Application(student=student, drive=drive, resume=resume)
    db.session.add(application)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        raise ServiceError("You already applied to this drive.")
    db.session.add(Notification(user_id=student.user_id, subject=f"Application {application.code} received",
                                body=f"{drive.opening.company.name}, {drive.opening.title}."))
    db.session.commit()
    return application
