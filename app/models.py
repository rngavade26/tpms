from sqlalchemy import CheckConstraint, UniqueConstraint

from . import clock
from .extensions import db

STUDENT, RECRUITER, TPO = "STUDENT", "RECRUITER", "TPO"
DEPARTMENTS = ["Computer", "Information Technology", "Electronics", "Electrical", "Mechanical", "Civil"]


class Company(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False, unique=True)
    industry = db.Column(db.String(80), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="PENDING")


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(200), nullable=False, unique=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="PENDING")
    failed_logins = db.Column(db.Integer, nullable=False, default=0)
    locked_until = db.Column(db.DateTime)
    company_id = db.Column(db.ForeignKey("company.id"))
    company = db.relationship("Company", backref="recruiters")
    profile = db.relationship("StudentProfile", back_populates="user", uselist=False)


# Only the hash is stored, so a leaked database does not leak usable links.
class ActivationToken(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.ForeignKey("user.id"), nullable=False)
    token_hash = db.Column(db.String(64), nullable=False, unique=True)
    expires_at = db.Column(db.DateTime, nullable=False)
    user = db.relationship("User")


class StudentProfile(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.ForeignKey("user.id"), nullable=False, unique=True)
    roll_no = db.Column(db.String(20), nullable=False, unique=True)
    department = db.Column(db.String(60))
    cgpa = db.Column(db.Float)
    backlogs = db.Column(db.Integer)
    passing_year = db.Column(db.Integer)
    status = db.Column(db.String(20), nullable=False, default="DRAFT")
    reject_reason = db.Column(db.String(300))
    # Goes up at every edit, so the TPO approves exactly what the page showed.
    version = db.Column(db.Integer, nullable=False, default=1)
    placement_status = db.Column(db.String(20), nullable=False, default="UNPLACED")
    user = db.relationship("User", back_populates="profile")
    resumes = db.relationship("Resume", back_populates="student", order_by="Resume.id")


class Resume(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.ForeignKey("student_profile.id"), nullable=False)
    title = db.Column(db.String(80), nullable=False)
    stored_name = db.Column(db.String(60), nullable=False)
    is_default = db.Column(db.Boolean, nullable=False, default=False)
    student = db.relationship("StudentProfile", back_populates="resumes")


class JobOpening(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.ForeignKey("company.id"), nullable=False)
    recruiter_id = db.Column(db.ForeignKey("user.id"), nullable=False)
    title = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text, nullable=False)
    ctc = db.Column(db.Integer, nullable=False)
    openings = db.Column(db.Integer, nullable=False)
    min_cgpa = db.Column(db.Float, nullable=False)
    max_backlogs = db.Column(db.Integer, nullable=False)
    departments = db.Column(db.JSON, nullable=False)
    passing_year = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="SUBMITTED")
    revision_note = db.Column(db.String(300))
    company = db.relationship("Company")
    recruiter = db.relationship("User")
    drive = db.relationship("PlacementDrive", back_populates="opening", uselist=False)
    __table_args__ = (CheckConstraint("ctc > 0"),)


class PlacementDrive(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    opening_id = db.Column(db.ForeignKey("job_opening.id"), nullable=False, unique=True)
    category = db.Column(db.String(20), nullable=False)
    drive_date = db.Column(db.Date, nullable=False)
    deadline = db.Column(db.Date, nullable=False)
    mode = db.Column(db.String(20), nullable=False)
    venue = db.Column(db.String(120), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="OPEN")
    opening = db.relationship("JobOpening", back_populates="drive")
    applications = db.relationship("Application", back_populates="drive", order_by="Application.id")
    interviews = db.relationship("Interview", back_populates="drive", order_by="Interview.round_no")

    # Students can apply up to the end of the deadline day.
    @property
    def is_open(self):
        return self.status == "OPEN" and clock.today() <= self.deadline

    @property
    def code(self):
        return f"DRV-{self.drive_date.year}-{self.id:03d}"


class Application(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.ForeignKey("student_profile.id"), nullable=False)
    drive_id = db.Column(db.ForeignKey("placement_drive.id"), nullable=False)
    resume_id = db.Column(db.ForeignKey("resume.id"), nullable=False)
    # Copied from the verified profile. A later profile edit must not change what the recruiter judges.
    cgpa = db.Column(db.Float, nullable=False)
    backlogs = db.Column(db.Integer, nullable=False)
    department = db.Column(db.String(60), nullable=False)
    status = db.Column(db.String(30), nullable=False, default="APPLIED")
    applied_at = db.Column(db.DateTime, nullable=False, default=lambda: clock.now())
    student = db.relationship("StudentProfile", backref="applications")
    drive = db.relationship("PlacementDrive", back_populates="applications")
    resume = db.relationship("Resume")
    slots = db.relationship("InterviewSlot", back_populates="application", order_by="InterviewSlot.starts_at")
    result = db.relationship("RoundResult", back_populates="application", uselist=False)
    offer = db.relationship("Offer", back_populates="application", uselist=False)
    __table_args__ = (UniqueConstraint("student_id", "drive_id"),)

    @classmethod
    def from_profile(cls, student, drive, resume, **kw):
        return cls(student=student, drive=drive, resume=resume, cgpa=student.cgpa,
                   backlogs=student.backlogs, department=student.department, **kw)

    @property
    def code(self):
        return f"APP-{self.applied_at.year}-{self.id:04d}"


class Interview(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    drive_id = db.Column(db.ForeignKey("placement_drive.id"), nullable=False)
    round_no = db.Column(db.Integer, nullable=False)
    kind = db.Column(db.String(30), nullable=False)
    venue = db.Column(db.String(120), nullable=False)
    starts_at = db.Column(db.DateTime, nullable=False)
    duration = db.Column(db.Integer, nullable=False)
    drive = db.relationship("PlacementDrive", back_populates="interviews")
    slots = db.relationship("InterviewSlot", back_populates="interview",
                            order_by="InterviewSlot.starts_at", cascade="all, delete-orphan")
    __table_args__ = (UniqueConstraint("drive_id", "round_no"),)


class InterviewSlot(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    interview_id = db.Column(db.ForeignKey("interview.id"), nullable=False)
    application_id = db.Column(db.ForeignKey("application.id"), nullable=False)
    starts_at = db.Column(db.DateTime, nullable=False)
    ends_at = db.Column(db.DateTime, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="BOOKED")
    interview = db.relationship("Interview", back_populates="slots")
    application = db.relationship("Application", back_populates="slots")


# The final outcome of a candidate's interviews. UC-06 needs it but no use case records it.
class RoundResult(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    application_id = db.Column(db.ForeignKey("application.id"), nullable=False, unique=True)
    round_no = db.Column(db.Integer, nullable=False)
    outcome = db.Column(db.String(20), nullable=False)
    remarks = db.Column(db.String(300))
    recorded_at = db.Column(db.DateTime, nullable=False, default=lambda: clock.now())
    application = db.relationship("Application", back_populates="result")


class Offer(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    application_id = db.Column(db.ForeignKey("application.id"), nullable=False, unique=True)
    designation = db.Column(db.String(120), nullable=False)
    ctc = db.Column(db.Integer, nullable=False)
    joining_date = db.Column(db.Date, nullable=False)
    expires_on = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="ISSUED")
    # Goes up at every revision, so the student answers exactly the terms the page showed.
    version = db.Column(db.Integer, nullable=False, default=1)
    # Never changes after the first issue, because the reference contains its year.
    issued_at = db.Column(db.DateTime, nullable=False, default=lambda: clock.now())
    responded_at = db.Column(db.DateTime)
    # Deferred so that lists do not load the PDF. Empty only until the new row has an id to print.
    letter = db.deferred(db.Column(db.LargeBinary))
    application = db.relationship("Application", back_populates="offer")
    __table_args__ = (CheckConstraint("ctc > 0"), CheckConstraint("expires_on < joining_date"))

    @property
    def code(self):
        return f"OFR-{self.issued_at.year}-{self.id:04d}"

    # Nothing runs at midnight to expire offers, so pages work it out from the date.
    @property
    def shown_status(self):
        return "EXPIRED" if self.status == "ISSUED" and clock.today() > self.expires_on else self.status


class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.ForeignKey("user.id"), nullable=False)
    subject = db.Column(db.String(200), nullable=False)
    body = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=lambda: clock.now())
    user = db.relationship("User")


class AuditLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    actor_id = db.Column(db.ForeignKey("user.id"))
    action = db.Column(db.String(200), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=lambda: clock.now())
