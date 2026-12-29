from datetime import datetime, timedelta

import pytest
from werkzeug.security import generate_password_hash

from app import clock, create_app
from app.extensions import db
from app.models import (Application, Company, JobOpening, PlacementDrive, Resume, StudentProfile, User)

NOW = datetime(2027, 1, 4, 10, 0)
PASSWORD = "Tpms@2027"
# A cheap hash keeps the suite fast. The real one is tested in test_auth.py.
FAST_HASH = generate_password_hash(PASSWORD, "pbkdf2:sha256:1")


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(clock, "now", lambda: NOW)
    app = create_app({"SQLALCHEMY_DATABASE_URI": "sqlite://", "WTF_CSRF_ENABLED": False,
                      "SECRET_KEY": "test", "UPLOAD_FOLDER": str(tmp_path), "TESTING": True})
    with app.app_context():
        yield app


# Builds valid records. A test changes only the field it is about.
class Make:
    def __init__(self):
        self.count = 0

    def add(self, row):
        db.session.add(row)
        db.session.commit()
        return row

    def user(self, role, **kw):
        self.count += 1
        return self.add(User(**{"name": f"User {self.count}", "email": f"u{self.count}@vjti.ac.in",
                                "role": role, "status": "ACTIVE", "password_hash": FAST_HASH, **kw}))

    def student(self, **kw):
        user = self.user("STUDENT")
        profile = self.add(StudentProfile(**{"user_id": user.id, "roll_no": f"R{self.count}", "cgpa": 8.0,
                                             "department": "Computer", "backlogs": 0, "passing_year": 2027,
                                             "status": "VERIFIED", **kw}))
        self.add(Resume(student=profile, title="Main", stored_name=f"{self.count}.pdf", is_default=True))
        return profile

    def recruiter(self):
        user = self.user("RECRUITER")
        user.company = Company(name=f"Company {self.count}", industry="IT", status="APPROVED")
        db.session.commit()
        return user

    def opening(self, recruiter=None, **kw):
        recruiter = recruiter or self.recruiter()
        return self.add(JobOpening(**{"company_id": recruiter.company_id, "recruiter_id": recruiter.id,
                                      "title": "Engineer", "description": "Build software", "ctc": 1200000,
                                      "openings": 5, "min_cgpa": 7.0, "max_backlogs": 0, "passing_year": 2027,
                                      "departments": ["Computer"], **kw}))

    def drive(self, recruiter=None, status="OPEN", category="REGULAR", **kw):
        opening = self.opening(recruiter, status="ACCEPTED", **kw)
        return self.add(PlacementDrive(opening=opening, category=category, mode="On campus", venue="Hall A",
                                       deadline=(NOW + timedelta(days=5)).date(),
                                       drive_date=(NOW + timedelta(days=10)).date(), status=status))

    def application(self, drive, student=None, status="APPLIED"):
        student = student or self.student()
        return self.add(Application(student=student, drive=drive, resume=student.resumes[0], status=status))


@pytest.fixture
def make(app):
    return Make()


@pytest.fixture
def login(app):
    def as_user(user):
        client = app.test_client()
        response = client.post("/login", data={"email": user.email, "password": PASSWORD})
        assert response.status_code == 302
        return client
    return as_user
