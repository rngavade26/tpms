import pytest

from app.errors import ServiceError
from app.extensions import db
from app.models import Notification
from app.shortlisting import service


def test_shortlist_updates_everyone_and_notifies(make):
    drive = make.drive(status="CLOSED")
    a, b, c = (make.application(drive) for _ in range(3))
    assert service.confirm(drive, [a.id, c.id]) == (2, 1)
    assert [x.status for x in (a, b, c)] == ["SHORTLISTED", "NOT_SHORTLISTED", "SHORTLISTED"]
    assert Notification.query.count() == 3


def test_open_drive_cannot_be_shortlisted(make):
    drive = make.drive()
    row = make.application(drive)
    with pytest.raises(ServiceError, match="after the application deadline"):
        service.confirm(drive, [row.id])


def test_drive_without_applicants(make):
    with pytest.raises(ServiceError, match="no applications"):
        service.confirm(make.drive(status="CLOSED"), [1])


def test_foreign_candidate_changes_nothing(make):
    drive = make.drive(status="CLOSED")
    mine, other = make.application(drive), make.application(make.drive(status="CLOSED"))
    with pytest.raises(ServiceError, match="not in this drive"):
        service.confirm(drive, [mine.id, other.id])
    assert mine.status == other.status == "APPLIED"


def test_failed_commit_leaves_no_partial_shortlist(make, monkeypatch):
    drive = make.drive(status="CLOSED")
    rows = [make.application(drive) for _ in range(2)]

    def fail():
        db.session.flush()
        # Every applicant must already be decided at the first and only commit.
        assert [r.status for r in rows] == ["SHORTLISTED", "NOT_SHORTLISTED"]
        raise RuntimeError("disk full")
    monkeypatch.setattr(db.session, "commit", fail)
    with pytest.raises(RuntimeError):
        service.confirm(drive, [rows[0].id])
    db.session.rollback()
    assert [r.status for r in rows] == ["APPLIED", "APPLIED"]


def test_cutoffs_preselect_matching_applicants(make):
    drive = make.drive(status="CLOSED")
    exact = make.application(drive, make.student(cgpa=8.5))
    make.application(drive, make.student(cgpa=8.49))
    make.application(drive, make.student(cgpa=9, backlogs=2))
    assert service.preselect(drive.applications, 8.5, 1) == {exact.id}


def test_only_the_drives_recruiter_can_shortlist(make, login):
    recruiter = make.recruiter()
    drive = make.drive(recruiter, status="CLOSED")
    row = make.application(drive)
    url = f"/recruiter/drives/{drive.id}/shortlist"
    assert login(make.recruiter()).post(url, data={"selected": row.id}).status_code == 404
    assert row.status == "APPLIED"
    assert login(recruiter).post(url, data={"selected": row.id}, follow_redirects=True).status_code == 200
    assert row.status == "SHORTLISTED"
