from datetime import timedelta

import pytest
from conftest import NOW

from app import clock
from app.drives import service
from app.errors import ServiceError
from app.models import Notification, PlacementDrive

TODAY = NOW.date()
DATA = {"title": "Engineer", "description": "Work", "ctc": 1200000, "openings": 5, "min_cgpa": 7.0,
        "max_backlogs": 0, "passing_year": 2027, "departments": ["Computer"]}


def publish(make, opening, drive_in=10, deadline_in=5, venue="Hall A"):
    return service.publish(make.user("TPO"), opening, "REGULAR", TODAY + timedelta(days=drive_in),
                           TODAY + timedelta(days=deadline_in), "On campus", venue)


def test_publish_opens_drive_and_notifies_only_eligible_students(make):
    good, _low, _unverified = make.student(), make.student(cgpa=6.0), make.student(status="SUBMITTED")
    opening = service.save_opening(make.recruiter(), DATA)
    drive = publish(make, opening)
    assert opening.status == "ACCEPTED" and drive.is_open
    assert [n.user_id for n in Notification.query.all()] == [good.user_id]


@pytest.mark.parametrize("change", [{"ctc": 0}, {"openings": 0}, {"min_cgpa": 11}, {"min_cgpa": float("nan")},
                                    {"max_backlogs": -1}, {"departments": []}, {"departments": ["Law"]}, {"title": ""}])
def test_invalid_proposal_rejected(make, change):
    with pytest.raises(ServiceError):
        service.save_opening(make.recruiter(), DATA | change)


def test_unapproved_company_cannot_post(make):
    recruiter = make.recruiter()
    recruiter.company.status = "PENDING"
    with pytest.raises(ServiceError, match="not approved"):
        service.save_opening(recruiter, DATA)


def test_notice_period_boundary(make):
    with pytest.raises(ServiceError, match="at least 3 days"):
        publish(make, make.opening(), drive_in=2, deadline_in=1)
    assert publish(make, make.opening(), drive_in=3, deadline_in=2)


@pytest.mark.parametrize("deadline_in", [10, 11, -1])
def test_deadline_must_be_before_drive_date(make, deadline_in):
    with pytest.raises(ServiceError, match="deadline"):
        publish(make, make.opening(), deadline_in=deadline_in)


def test_venue_clash_rejected(make):
    publish(make, make.opening())
    with pytest.raises(ServiceError, match="already booked"):
        publish(make, make.opening(), venue="hall a")
    assert PlacementDrive.query.count() == 1
    assert publish(make, make.opening(), venue="Hall B")


def test_revision_and_resubmit(make):
    recruiter = make.recruiter()
    opening = service.save_opening(recruiter, DATA)
    with pytest.raises(ServiceError, match="sent back"):
        service.save_opening(recruiter, DATA, opening)
    service.request_revision(make.user("TPO"), opening, "Raise CTC")
    assert (opening.status, opening.revision_note) == ("REVISION", "Raise CTC")
    service.save_opening(recruiter, DATA | {"ctc": 1500000}, opening)
    assert (opening.status, opening.ctc) == ("SUBMITTED", 1500000)


def test_proposal_cannot_be_published_twice(make):
    opening = make.opening()
    publish(make, opening)
    with pytest.raises(ServiceError, match="not waiting"):
        publish(make, opening, venue="Hall B")


def test_recruiter_cannot_open_another_recruiters_proposal(make, login):
    opening = make.opening(status="REVISION")
    assert login(make.recruiter()).get(f"/recruiter/openings/{opening.id}/edit").status_code == 404


def test_drive_closes_after_deadline_day(make, monkeypatch):
    drive = make.drive()
    monkeypatch.setattr(clock, "now", lambda: NOW.replace(hour=23) + timedelta(days=5))
    assert drive.is_open
    monkeypatch.setattr(clock, "now", lambda: NOW + timedelta(days=6))
    assert not drive.is_open
