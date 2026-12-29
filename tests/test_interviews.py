from datetime import timedelta

import pytest
from conftest import NOW

from app.errors import ServiceError
from app.interviews import service
from app.models import Interview, InterviewSlot, Notification

START = (NOW + timedelta(days=12)).replace(hour=9, minute=0)


def shortlisted(make, count=1, students=None):
    drive = make.drive(status="CLOSED")
    for student in students or [make.student() for _ in range(count)]:
        make.application(drive, student, "SHORTLISTED")
    return drive


def schedule(drive, start=START, venue="Lab 301", duration=30, round_no=1, interview=None):
    return service.schedule(drive, round_no, "Technical", venue, start, duration, interview)


def test_slots_are_consecutive_and_candidates_notified(make):
    drive = shortlisted(make, 3)
    round_ = schedule(drive, duration=45)
    assert [f"{s.starts_at:%H:%M}-{s.ends_at:%H:%M}" for s in round_.slots] == ["09:00-09:45", "09:45-10:30", "10:30-11:15"]
    assert {a.status for a in drive.applications} == {"INTERVIEW_SCHEDULED"}
    assert Notification.query.count() == 3


def test_preview_saves_nothing(make):
    drive = shortlisted(make, 2)
    assert len(service.preview(drive, 1, "HR", "Lab 301", START, 30)) == 2
    assert Interview.query.count() == InterviewSlot.query.count() == 0


@pytest.mark.parametrize("duration,ok", [(9, False), (10, True), (120, True), (121, False)])
def test_duration_limits(make, duration, ok):
    drive = shortlisted(make)
    if ok:
        assert schedule(drive, duration=duration)
    else:
        with pytest.raises(ServiceError, match="10 to 120"):
            schedule(drive, duration=duration)


def test_no_shortlisted_candidates(make):
    drive = make.drive(status="CLOSED")
    make.application(drive)
    with pytest.raises(ServiceError, match="No shortlisted"):
        schedule(drive)


def test_open_drive_and_past_start_refused(make):
    with pytest.raises(ServiceError, match="Close the drive"):
        schedule(make.drive())
    with pytest.raises(ServiceError, match="future"):
        schedule(shortlisted(make), start=NOW - timedelta(minutes=1))


def test_slots_must_fit_in_one_day(make):
    with pytest.raises(ServiceError, match="one day"):
        schedule(shortlisted(make, 3), start=START.replace(hour=22), duration=60)


def test_venue_conflict_but_touching_slots_allowed(make):
    schedule(shortlisted(make, 2))
    with pytest.raises(ServiceError, match="already booked"):
        schedule(shortlisted(make), venue="LAB 301", start=START + timedelta(minutes=45))
    assert schedule(shortlisted(make), start=START + timedelta(minutes=60))


def test_candidate_conflict_across_drives(make):
    student = make.student()
    schedule(shortlisted(make, students=[student]))
    with pytest.raises(ServiceError, match="has another interview"):
        schedule(shortlisted(make, students=[student]), venue="Lab 9", start=START + timedelta(minutes=15))


def test_reschedule_moves_slots_and_sends_revised_notice(make):
    drive = shortlisted(make, 2)
    round_ = schedule(drive)
    schedule(drive, start=START + timedelta(minutes=30), interview=round_)
    assert InterviewSlot.query.count() == 2
    assert f"{round_.slots[0].starts_at:%H:%M}" == "09:30"
    assert Notification.query.filter(Notification.subject.like("Revised%")).count() == 2


def test_same_round_cannot_be_created_twice(make):
    drive = shortlisted(make)
    schedule(drive)
    with pytest.raises(ServiceError, match="already exists"):
        schedule(drive, start=START + timedelta(days=1))
    assert Interview.query.count() == 1


def test_interview_of_another_drive_is_not_found(make, login):
    round_, other = schedule(shortlisted(make)), shortlisted(make)
    assert login(make.user("TPO")).get(f"/tpo/drives/{other.id}/interviews/{round_.id}").status_code == 404
