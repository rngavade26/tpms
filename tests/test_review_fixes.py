# Regression tests for the defects found in docs/reviews/lab1-review.md. Numbers match the findings.
import threading
import time
from datetime import timedelta

import pytest
from conftest import FAST_HASH, NOW

from app import create_app
from app.applications import service as applications
from app.auth import service as auth
from app.drives import service as drives
from app.errors import ServiceError
from app.extensions import db
from app.interviews import service as interviews
from app.models import Interview, Notification, PlacementDrive, User
from app.shortlisting import service as shortlisting
from app.students import service as students

HUGE = "99999999999999999999"
IN_12_DAYS = (NOW + timedelta(days=12)).replace(hour=9, minute=0)


# 1: the recruiter judges the verified values the student applied with.
def test_editing_profile_after_applying_does_not_change_shortlisting(make, login):
    recruiter = make.recruiter()
    student, drive = make.student(cgpa=7.1), make.drive(recruiter)
    applications.apply(student, drive, student.resumes[0].id)
    students.save_profile(student, "Computer", "10", "0", "2027")
    drives.close(make.user("TPO"), drive)
    assert shortlisting.preselect(drive.applications, 9.5, 0) == set()
    page = login(recruiter).get(f"/recruiter/drives/{drive.id}/shortlist").get_data(as_text=True)
    assert "<td>7.1</td>" in page


# 2: a hostile email must be refused quickly.
def test_long_email_is_refused_quickly(app):
    start = time.perf_counter()
    with pytest.raises(ServiceError):
        auth.clean_email("a@" + "." * 8000 + "@")
    assert time.perf_counter() - start < 0.2


# 3: the TPO approves only the version shown on the page.
def test_tpo_cannot_approve_a_profile_that_changed(make, login):
    student = make.student(status="SUBMITTED", cgpa=6.0)
    tpo = login(make.user("TPO"))
    page = tpo.get("/tpo/approvals").get_data(as_text=True)
    assert 'name="version" value="1"' in page
    students.save_profile(student, "Computer", "10", "0", "2027")
    url = f"/tpo/approvals/students/{student.id}"
    assert b"changed" in tpo.post(url, data={"decision": "approve", "version": "1"}, follow_redirects=True).data
    assert student.status == "SUBMITTED"
    tpo.post(url, data={"decision": "approve", "version": "2"})
    assert student.status == "VERIFIED"


# 4: two requests at the same moment cannot book one venue twice.
def test_parallel_requests_cannot_double_book(tmp_path, make, monkeypatch):
    app = create_app({"SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'race.db'}", "SECRET_KEY": "t",
                      "UPLOAD_FOLDER": str(tmp_path)})
    with app.app_context():
        ids = []
        for _ in range(2):
            drive = make.drive(status="CLOSED")
            make.application(drive, status="SHORTLISTED")
            ids.append(drive.id)
    real, results = interviews.find_conflict, []

    def slow(*args):
        answer = real(*args)
        time.sleep(0.4)
        return answer
    monkeypatch.setattr(interviews, "find_conflict", slow)

    def book(drive_id):
        with app.app_context():
            try:
                interviews.schedule(db.session.get(PlacementDrive, drive_id), 1, "HR", "Lab", IN_12_DAYS, 30)
                results.append("saved")
            except ServiceError:
                results.append("refused")
    threads = [threading.Thread(target=book, args=(i,)) for i in ids]
    [t.start() for t in threads]
    [t.join() for t in threads]
    with app.app_context():
        assert Interview.query.count() == 1
        db.engine.dispose()
    assert sorted(results) == ["refused", "saved"]


# 5: odd input gives a message or 404, never a crash.
OPENING = {"title": "E", "description": "W", "ctc": "1", "openings": "1", "min_cgpa": "7", "max_backlogs": "0",
           "passing_year": "2027", "departments": "Computer"}


@pytest.mark.parametrize("field,value", [("ctc", HUGE), ("openings", HUGE), ("max_backlogs", HUGE),
                                         ("passing_year", HUGE), ("passing_year", "-5")])
def test_out_of_range_numbers_in_a_proposal(make, login, field, value):
    page = login(make.recruiter()).post("/recruiter/openings/new", data=OPENING | {field: value})
    assert page.status_code == 200 and b"must be a whole number" in page.data


def test_out_of_range_ids_and_backlogs(make, login):
    student, drive = make.student(), make.drive()
    client = login(student.user)
    assert client.get(f"/drives/{HUGE}").status_code == 404
    assert client.post(f"/drives/{drive.id}/apply", data={"resume_id": HUGE}).status_code == 302
    assert client.post("/profile", data={"department": "Civil", "cgpa": "8", "backlogs": HUGE,
                                         "passing_year": "2027"}).status_code == 200


@pytest.mark.parametrize("change", [{"round_no": HUGE}, {"time": "10:00+05:30"}, {"date": "9999-12-31", "time": "23:50"}])
def test_odd_interview_input(make, login, change):
    drive = make.drive(status="CLOSED")
    make.application(drive, status="SHORTLISTED")
    form = {"round_no": "1", "kind": "HR", "venue": "Lab", "date": "2027-01-16", "time": "10:00", "duration": "30",
            "action": "confirm"} | change
    assert login(make.user("TPO")).post(f"/tpo/drives/{drive.id}/interviews", data=form).status_code == 200
    assert Interview.query.count() == 0


# 6: activation links cannot point to a host chosen by the sender of the request.
def test_unknown_host_header_is_refused(make, app):
    make.user("STUDENT", email="new@vjti.ac.in", status="PENDING")
    reply = app.test_client().post("/resend-activation", data={"email": "new@vjti.ac.in"}, headers={"Host": "evil.example"})
    assert reply.status_code == 400 and Notification.query.count() == 0


# 7: drives and interviews share the same rooms, online drives use none.
def test_interview_cannot_use_a_room_booked_for_another_drive(make):
    make.drive()
    mine = make.drive(status="CLOSED")
    mine.venue = "Hall B"
    make.application(mine, status="SHORTLISTED")
    start = (NOW + timedelta(days=10)).replace(hour=9)
    with pytest.raises(ServiceError, match="booked"):
        interviews.schedule(mine, 1, "HR", "hall a", start, 30)
    assert interviews.schedule(mine, 1, "HR", "Hall B", start, 30)
    with pytest.raises(ServiceError, match="booked"):
        drives.publish(make.user("TPO"), make.opening(), "REGULAR", start.date(), start.date() - timedelta(days=1),
                       "On campus", "Hall B")


def test_online_drives_do_not_clash(make):
    day = (NOW + timedelta(days=10)).date()
    for _ in range(2):
        assert drives.publish(make.user("TPO"), make.opening(), "REGULAR", day, day - timedelta(days=1), "Online", "Online")


# 8: a drive where nobody qualifies can be finished, but not by accident.
def test_reject_all_needs_confirmation(make):
    drive = make.drive(status="CLOSED")
    row = make.application(drive)
    with pytest.raises(ServiceError, match="at least one"):
        shortlisting.confirm(drive, [])
    assert shortlisting.confirm(drive, [], reject_all=True) == (0, 1)
    assert row.status == "NOT_SHORTLISTED" and Notification.query.count() == 1


# 9: placed students hear only about DREAM drives.
def test_placed_students_are_told_only_about_dream_drives(make):
    make.student(placement_status="PLACED")
    day = (NOW + timedelta(days=10)).date()
    for category, count in (("REGULAR", 0), ("DREAM", 1)):
        drives.publish(make.user("TPO"), make.opening(), category, day, day - timedelta(days=1), "Online", "Online")
        assert Notification.query.count() == count


# Small points from the review.
def test_last_slot_may_end_at_midnight(make):
    drive = make.drive(status="CLOSED")
    make.application(drive, status="SHORTLISTED")
    assert interviews.schedule(drive, 1, "HR", "Lab", IN_12_DAYS.replace(hour=23), 60)


def test_only_the_tpo_can_approve_or_close(make, login):
    student, drive = make.student(status="SUBMITTED"), make.drive()
    for client in (login(student.user), login(make.recruiter())):
        for url in (f"/tpo/approvals/students/{student.id}", "/tpo/approvals/companies/1", f"/tpo/drives/{drive.id}/close"):
            assert client.post(url, data={"decision": "approve", "version": "1"}).status_code == 403
    assert student.status == "SUBMITTED" and drive.is_open
    assert User.query.filter_by(password_hash=FAST_HASH).count() >= 2
