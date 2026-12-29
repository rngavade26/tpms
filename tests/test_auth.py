import re
from datetime import timedelta

import pytest
from conftest import NOW, PASSWORD

from app import clock, create_app
from app.auth import service
from app.errors import ServiceError
from app.models import ActivationToken, AuditLog, Notification, User


def register(email="rucha@ce.vjti.ac.in", roll="262051017", password=PASSWORD):
    return service.register_student("Rucha Gavade", roll, email, password, lambda t: f"/activate/{t}")


def last_token():
    body = Notification.query.order_by(Notification.id.desc()).first().body
    return re.search(r"/activate/(\S+)", body)[1]


def test_register_then_activate(app):
    user = register()
    assert user.status == "PENDING" and user.profile.roll_no == "262051017"
    assert PASSWORD not in user.password_hash
    service.activate(last_token())
    assert service.login("RUCHA@ce.vjti.ac.in", PASSWORD).status == "ACTIVE"


def test_login_refused_before_activation(app):
    register()
    with pytest.raises(ServiceError, match="not active"):
        service.login("rucha@ce.vjti.ac.in", PASSWORD)


@pytest.mark.parametrize("email", ["rucha@gmail.com", "rucha@evilvjti.ac.in", "rucha@vjti.ac.in.evil.com"])
def test_other_domains_rejected(app, email):
    with pytest.raises(ServiceError, match="institute email"):
        register(email)


@pytest.mark.parametrize("password", ["Ab1@", "alllower1@", "ALLUPPER1@", "NoDigits@@", "NoSymbol11"])
def test_weak_password_rejected(app, password):
    with pytest.raises(ServiceError, match="Password needs"):
        register(password=password)


@pytest.mark.parametrize("email,roll", [("rucha@ce.vjti.ac.in", "1"), ("other@vjti.ac.in", "262051017")])
def test_duplicate_account_rejected(app, email, roll):
    register()
    with pytest.raises(ServiceError, match="already exists"):
        register(email, roll)
    assert User.query.count() == 1


def test_token_expires_after_24_hours(app, monkeypatch):
    register()
    monkeypatch.setattr(clock, "now", lambda: NOW + timedelta(hours=24, seconds=1))
    with pytest.raises(ServiceError, match="expired"):
        service.activate(last_token())


def test_resend_replaces_old_link_and_link_works_once(app):
    register()
    old = last_token()
    service.resend_activation("rucha@ce.vjti.ac.in", lambda t: f"/activate/{t}")
    with pytest.raises(ServiceError):
        service.activate(old)
    new = last_token()
    service.activate(new)
    with pytest.raises(ServiceError):
        service.activate(new)
    assert ActivationToken.query.count() == 0


def test_account_locks_for_15_minutes_after_5_failures(app, make, monkeypatch):
    user = make.user("STUDENT")
    for _ in range(4):
        with pytest.raises(ServiceError, match="Wrong"):
            service.login(user.email, "bad")
    with pytest.raises(ServiceError, match="locked"):
        service.login(user.email, "bad")
    with pytest.raises(ServiceError, match="locked"):
        service.login(user.email, PASSWORD)
    assert AuditLog.query.count() == 1
    monkeypatch.setattr(clock, "now", lambda: NOW + timedelta(minutes=16))
    assert service.login(user.email, PASSWORD) is user


def test_recruiter_waits_for_company_approval(app, make, login):
    recruiter = service.register_recruiter("Asha", "asha@acme.com", PASSWORD, "Acme", "IT")
    with pytest.raises(ServiceError, match="not active"):
        service.login("asha@acme.com", PASSWORD)
    tpo = login(make.user("TPO"))
    tpo.post(f"/tpo/approvals/companies/{recruiter.company_id}", data={"decision": "approve"})
    assert service.login("asha@acme.com", PASSWORD).company.status == "APPROVED"


TPO_PAGES = ["/tpo/approvals", "/tpo/drives", "/tpo/openings/1", "/tpo/drives/1/interviews"]
RECRUITER_PAGES = ["/recruiter/openings", "/recruiter/openings/new", "/recruiter/drives", "/recruiter/drives/1/shortlist"]
STUDENT_PAGES = ["/profile", "/drives", "/drives/1", "/drives/1/apply", "/applications", "/applications/1"]


@pytest.mark.parametrize("role,allowed", [("STUDENT", STUDENT_PAGES), ("RECRUITER", RECRUITER_PAGES), ("TPO", TPO_PAGES)])
def test_each_role_is_blocked_from_other_roles_pages(make, login, role, allowed):
    client = login(make.user(role))
    for page in TPO_PAGES + RECRUITER_PAGES + STUDENT_PAGES:
        if page not in allowed:
            assert client.get(page).status_code == 403, page


def test_anonymous_user_is_sent_to_login(app):
    for page in TPO_PAGES + RECRUITER_PAGES + STUDENT_PAGES + ["/notifications", "/resumes/1"]:
        assert app.test_client().get(page).location == "/login", page


def test_outbox_exists_only_in_development(app):
    assert app.test_client().get("/dev/outbox").status_code == 404
    app.config["DEV_OUTBOX"] = True
    assert app.test_client().get("/dev/outbox").status_code == 200


def test_post_without_csrf_token_is_refused(tmp_path):
    app = create_app({"SQLALCHEMY_DATABASE_URI": "sqlite://", "SECRET_KEY": "t", "UPLOAD_FOLDER": str(tmp_path)})
    assert app.test_client().post("/login", data={"email": "a", "password": "b"}).status_code == 400
