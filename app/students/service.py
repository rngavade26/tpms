import secrets
from pathlib import Path

from flask import current_app

from ..errors import ServiceError
from ..extensions import db
from ..forms import cgpa_value, whole_number
from ..models import DEPARTMENTS, Application, JobOpening, PlacementDrive, Resume

MAX_RESUME = 2 * 1024 * 1024


def save_profile(profile, department, cgpa, backlogs, passing_year):
    if department not in DEPARTMENTS:
        raise ServiceError("Choose a department from the list.")
    cgpa = cgpa_value(cgpa)
    backlogs = whole_number(backlogs, "Backlogs", 0, 50)
    passing_year = whole_number(passing_year, "Passing year", 2000, 2100)
    profile.department, profile.cgpa = department, cgpa
    profile.backlogs, profile.passing_year = backlogs, passing_year
    # Any change to academic details must be verified again.
    profile.status, profile.reject_reason = "SUBMITTED", None
    profile.version += 1
    db.session.commit()


def add_resume(profile, title, upload):
    data = upload.read(MAX_RESUME + 1) if upload else b""
    if not title.strip():
        raise ServiceError("Give the resume a title.")
    if not data.startswith(b"%PDF-"):
        raise ServiceError("Upload the resume as a PDF file.")
    if len(data) > MAX_RESUME:
        raise ServiceError("A resume can be at most 2 MB.")
    # The stored name is random, so the uploaded file name never reaches the disk.
    stored = secrets.token_hex(16) + ".pdf"
    (Path(current_app.config["UPLOAD_FOLDER"]) / stored).write_bytes(data)
    db.session.add(Resume(student=profile, title=title.strip()[:80], stored_name=stored,
                          is_default=not profile.resumes))
    db.session.commit()


# A recruiter sees a resume only if it was sent to one of the recruiter's own drives.
def can_read_resume(user, resume):
    if user.role == "TPO" or resume.student.user_id == user.id:
        return True
    return user.role == "RECRUITER" and db.session.query(
        Application.query.join(PlacementDrive).join(JobOpening)
        .filter(Application.resume_id == resume.id, JobOpening.recruiter_id == user.id).exists()).scalar()
