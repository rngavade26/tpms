import hashlib
import re
import secrets
from datetime import timedelta

from flask import current_app
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from .. import clock
from ..errors import ServiceError
from ..extensions import db
from ..models import (RECRUITER, STUDENT, ActivationToken, AuditLog, Company, Notification,
                      StudentProfile, User)

TOKEN_LIFE = timedelta(hours=24)
MAX_FAILED_LOGINS = 5
LOCK_TIME = timedelta(minutes=15)
# Checked when the email is unknown, so both cases take the same time.
DUMMY_HASH = generate_password_hash("not-a-real-password")


def clean_email(email):
    email = email.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ServiceError("Enter a valid email address.")
    return email


def check_password_policy(password):
    rules = [r".{8,}", r"[a-z]", r"[A-Z]", r"\d", r"[^A-Za-z0-9]"]
    if not all(re.search(rule, password) for rule in rules):
        raise ServiceError("Password needs at least 8 characters with upper case, lower case, a digit and a symbol.")


def register_student(name, roll_no, email, password, make_link):
    name, roll_no, email = name.strip(), roll_no.strip().upper(), clean_email(email)
    if not name or not roll_no:
        raise ServiceError("Name and roll number are required.")
    domain, allowed = email.split("@")[1], current_app.config["INSTITUTE_DOMAIN"]
    if domain != allowed and not domain.endswith("." + allowed):
        raise ServiceError(f"Use your institute email address ({allowed}).")
    check_password_policy(password)
    user = User(name=name, email=email, role=STUDENT, password_hash=generate_password_hash(password))
    user.profile = StudentProfile(roll_no=roll_no)
    db.session.add(user)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        raise ServiceError("An account with this email or roll number already exists. Please log in.")
    send_activation(user, make_link)
    db.session.commit()
    return user


# Deletes older tokens first, so only the newest link works.
def send_activation(user, make_link):
    ActivationToken.query.filter_by(user_id=user.id).delete()
    token = secrets.token_urlsafe(32)
    db.session.add(ActivationToken(user_id=user.id, token_hash=hash_token(token),
                                   expires_at=clock.now() + TOKEN_LIFE))
    db.session.add(Notification(user_id=user.id, subject="Activate your TPMS account",
                                body=f"Open this link within 24 hours: {make_link(token)}"))


def hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()


def resend_activation(email, make_link):
    user = User.query.filter_by(email=email.strip().lower(), role=STUDENT, status="PENDING").first()
    if user:
        send_activation(user, make_link)
        db.session.commit()


def activate(token):
    row = ActivationToken.query.filter_by(token_hash=hash_token(token)).first()
    if row is None or row.expires_at < clock.now():
        raise ServiceError("This activation link is invalid or has expired. Request a new one.")
    row.user.status = "ACTIVE"
    db.session.delete(row)
    db.session.commit()


def register_recruiter(name, email, password, company_name, industry):
    name, company_name, industry = name.strip(), company_name.strip(), industry.strip()
    email = clean_email(email)
    if not name or not company_name or not industry:
        raise ServiceError("Name, company and industry are required.")
    check_password_policy(password)
    user = User(name=name, email=email, role=RECRUITER, password_hash=generate_password_hash(password),
                company=Company(name=company_name, industry=industry))
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ServiceError("This email or company is already registered.")
    return user


def login(email, password):
    user = User.query.filter_by(email=email.strip().lower()).first()
    if user is None:
        check_password_hash(DUMMY_HASH, password)
        raise ServiceError("Wrong email or password.")
    now = clock.now()
    if user.locked_until and user.locked_until > now:
        raise ServiceError("Account locked after 5 wrong passwords. Try again after 15 minutes.")
    if not check_password_hash(user.password_hash, password):
        user.failed_logins += 1
        if user.failed_logins >= MAX_FAILED_LOGINS:
            user.failed_logins, user.locked_until = 0, now + LOCK_TIME
            db.session.add(AuditLog(actor_id=user.id, action="Account locked after 5 wrong passwords"))
            db.session.commit()
            raise ServiceError("Account locked after 5 wrong passwords. Try again after 15 minutes.")
        db.session.commit()
        raise ServiceError("Wrong email or password.")
    if user.status != "ACTIVE":
        raise ServiceError("Account is not active yet. Students must open the activation link; "
                           "recruiters must wait for TPO approval.")
    user.failed_logins, user.locked_until = 0, None
    db.session.commit()
    return user
