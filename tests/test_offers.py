# Acceptance tests for UC-06 Issue Offer and UC-07 Respond to Offer. AC numbers are from docs/agents/01-plan.md.
import html
import re
import threading
import time
import zlib
from datetime import timedelta

import pytest
from conftest import NOW
from flask import current_app
from sqlalchemy import inspect

from app import clock, create_app
from app.applications import service as applications
from app.drives import service as drives
from app.errors import ServiceError
from app.extensions import db
from app.interviews import service as interviews
from app.models import (Application, AuditLog, Interview, InterviewSlot, Notification, Offer, PlacementDrive, RoundResult,
                        StudentProfile)
from app.offers import service

TODAY = NOW.date()
PENDING = ["APPLIED", "SHORTLISTED", "INTERVIEW_SCHEDULED", "SELECTED", "OFFERED"]


def day(n):
    return TODAY + timedelta(days=n)


def terms(**kw):
    return {"designation": "Engineer", "ctc": "1200000", "joining_date": day(60).isoformat(),
            "expires_on": day(7).isoformat(), "version": "0", "action": "confirm", **kw}


def slot(make, application, start, round_no=1, venue="Lab 1"):
    round_ = make.add(Interview(drive=application.drive, round_no=round_no, kind="HR", venue=venue, starts_at=start,
                                duration=30))
    return make.add(InterviewSlot(interview=round_, application=application, starts_at=start,
                                  ends_at=start + timedelta(minutes=30)))


def interviewed(make, recruiter=None, student=None, start=NOW - timedelta(hours=2), category="REGULAR"):
    row = make.application(make.drive(recruiter, "CLOSED", category), student, "INTERVIEW_SCHEDULED")
    slot(make, row, start)
    return row


def issued(make, student=None, category="REGULAR", recruiter=None, **kw):
    row = make.application(make.drive(recruiter, "CLOSED", category), student, "SELECTED")
    details = {"designation": "Engineer", "ctc": 1200000, "joining_date": day(60), "expires_on": day(7), "version": 0, **kw}
    return service.save_offer(row.drive.opening.recruiter, row, **details)


def accept(offer):
    service.respond(offer.application.student, offer, "accept", offer.version, True)


def answer(client, offer, **kw):
    data = {"decision": "accept", "version": str(offer.version), "confirm": "yes", **kw}
    return client.post(f"/offers/{offer.id}/respond", data=data, follow_redirects=True).get_data(as_text=True)


def notices(user):
    return Notification.query.filter_by(user_id=user.id).order_by(Notification.id).all()


def move_clock(monkeypatch, days):
    monkeypatch.setattr(clock, "now", lambda: NOW + timedelta(days=days))


# The text drawn on the pages of a letter.
def letter_text(data):
    streams = re.findall(rb"stream\r?\n(.*?)\r?\nendstream", data, re.S)
    drawn = b""
    for stream in streams:
        try:
            drawn += zlib.decompress(stream)
        except zlib.error:
            drawn += stream
    parts = re.findall(rb"\(((?:\\.|[^\\)])*)\) ?Tj", drawn, re.S)
    return re.sub(r"\\(.)", r"\1", " ".join(p.decode("latin-1") for p in parts))


# ---------- UC-06: interview result ----------

@pytest.mark.parametrize("outcome", ["SELECTED", "NOT_SELECTED"])
def test_ac01_result_is_saved_and_student_told_without_remarks(make, login, outcome):
    row = interviewed(make)
    page = login(row.drive.opening.recruiter).post(f"/recruiter/applications/{row.id}/result", follow_redirects=True,
                                                    data={"outcome": outcome, "remarks": "weak in SQL"})
    assert page.status_code == 200 and b"weak in SQL" in page.data
    assert (row.status, row.result.outcome, row.result.round_no) == (outcome, outcome, 1)
    note, = notices(row.student.user)
    assert "SQL" not in note.subject + note.body


@pytest.mark.parametrize("ends_in,ok", [(0, True), (1, False)])
def test_ac01_ac02_result_is_possible_from_the_moment_the_slot_ends(make, ends_in, ok):
    row = interviewed(make, start=NOW - timedelta(minutes=30 - ends_in))
    if ok:
        service.record_result(row.drive.opening.recruiter, row, "SELECTED")
        assert row.status == "SELECTED"
    else:
        with pytest.raises(ServiceError, match="not finished"):
            service.record_result(row.drive.opening.recruiter, row, "SELECTED")


def test_ac02_result_waits_for_every_round_and_stores_the_last(make, monkeypatch):
    row = interviewed(make)
    slot(make, row, NOW + timedelta(days=1), 2)
    recruiter = row.drive.opening.recruiter
    with pytest.raises(ServiceError):
        service.record_result(recruiter, row, "SELECTED")
    assert row.status == "INTERVIEW_SCHEDULED" and RoundResult.query.count() == Notification.query.count() == 0
    move_clock(monkeypatch, 2)
    service.record_result(recruiter, row, "SELECTED")
    assert row.result.round_no == 2


def test_ac02_result_refused_without_slot_for_bad_outcome_and_twice(make, login):
    recruiter = make.recruiter()
    row = interviewed(make, recruiter)
    no_slot = make.application(row.drive, status="INTERVIEW_SCHEDULED")
    client = login(recruiter)

    def send(a, **data):
        client.post(f"/recruiter/applications/{a.id}/result", data=data)
    send(no_slot, outcome="SELECTED")
    for outcome in ("OFFERED", "selected", ""):
        send(row, outcome=outcome)
    send(row)
    assert RoundResult.query.count() == Notification.query.count() == 0
    send(row, outcome="NOT_SELECTED")
    send(row, outcome="SELECTED")
    assert RoundResult.query.one().outcome == row.status == "NOT_SELECTED"
    assert Notification.query.count() == 1 and no_slot.status == "INTERVIEW_SCHEDULED"


# ---------- UC-06: issue and revise ----------

def test_ac03_ac10_issue_sent_twice_gives_one_offer_and_one_notice(make, login):
    row = make.application(make.drive(status="CLOSED"), status="SELECTED")
    client, url = login(row.drive.opening.recruiter), f"/recruiter/applications/{row.id}/offer"
    client.post(url, data=terms())
    again = client.post(url, data=terms(ctc="1"), follow_redirects=True)
    offer, note = Offer.query.one(), Notification.query.one()
    assert (offer.status, offer.version, offer.ctc, row.status) == ("ISSUED", 1, 1200000, "OFFERED")
    assert note.user_id == row.student.user_id and offer.code in note.subject + note.body
    assert b"Open it again" in again.data


def test_ac04_letter_is_fast_and_contains_every_term(make):
    start = time.perf_counter()
    offer = issued(make, designation="Data Engineer (R&D)", ctc=1234567)
    assert time.perf_counter() - start < 5
    assert offer.letter.startswith(b"%PDF-")
    text = letter_text(offer.letter)
    student = offer.application.student
    for part in (offer.code, student.user.name, student.roll_no, "Data Engineer (R&D)", "1,234,567", "05 Mar 2027",
                 "11 Jan 2027"):
        assert part in text, (part, text)


def test_ac05_preview_shows_terms_and_saves_nothing(make, login):
    row = make.application(make.drive(status="CLOSED"), status="SELECTED")
    page = login(row.drive.opening.recruiter).post(f"/recruiter/applications/{row.id}/offer",
                                                    data=terms(action="preview", designation="Architect", ctc="1500000"))
    text = page.get_data(as_text=True)
    assert "Confirm and send offer" in text and "Architect" in text and "1,500,000" in text and "05 Mar 2027" in text
    assert Offer.query.count() == Notification.query.count() == AuditLog.query.count() == 0 and row.status == "SELECTED"


def test_ac06_revising_changes_terms_letter_version_and_notice(make, login):
    offer = issued(make)
    code, old = offer.code, offer.letter
    login(offer.application.drive.opening.recruiter).post(
        f"/recruiter/applications/{offer.application_id}/offer",
        data=terms(version="1", ctc="1800000", designation="Lead", joining_date=day(90).isoformat()))
    assert Offer.query.count() == 1
    assert (offer.version, offer.ctc, offer.designation, offer.joining_date, offer.code) == (2, 1800000, "Lead", day(90), code)
    assert offer.letter != old and "1,800,000" in letter_text(offer.letter) and "Lead" in letter_text(offer.letter)
    assert "Revised offer" in notices(offer.application.student.user)[-1].subject


@pytest.mark.parametrize("stored", [False, True])
def test_ac07_expired_offer_can_be_revised_and_accepted(make, login, monkeypatch, stored):
    offer = issued(make)
    row, student = offer.application, offer.application.student
    move_clock(monkeypatch, 8)
    if stored:
        with pytest.raises(ServiceError):
            accept(offer)
        assert offer.status == "EXPIRED"
    login(row.drive.opening.recruiter).post(f"/recruiter/applications/{row.id}/offer",
                                            data=terms(version="1", expires_on=day(20).isoformat()))
    assert (offer.status, offer.shown_status, offer.version, row.status) == ("ISSUED", "ISSUED", 2, "OFFERED")
    accept(offer)
    assert student.placement_status == "PLACED"


@pytest.mark.parametrize("status", ["ACCEPTED", "DECLINED", "WITHDRAWN"])
def test_ac07_finished_offer_cannot_be_revised(make, login, status):
    offer = issued(make)
    offer.status = offer.application.status = status
    db.session.commit()
    client, url = login(offer.application.drive.opening.recruiter), f"/recruiter/applications/{offer.application_id}/offer"
    assert client.get(url).status_code == 302
    client.post(url, data=terms(version="1", ctc="5"))
    assert (offer.status, offer.version, offer.ctc) == (status, 1, 1200000)


def test_ac08_placed_student_gets_offers_only_from_dream_drives(make, login):
    student, recruiter = make.student(placement_status="PLACED"), make.recruiter()
    client = login(recruiter)
    for category, count in (("REGULAR", 0), ("DREAM", 1)):
        row = make.application(make.drive(recruiter, "CLOSED", category), student, "SELECTED")
        page = client.post(f"/recruiter/applications/{row.id}/offer", data=terms(), follow_redirects=True)
        assert Offer.query.count() == count
        assert (b"Placement policy" in page.data) == (category == "REGULAR")


@pytest.mark.parametrize("change,label", [
    ({"ctc": "0"}, "CTC"), ({"ctc": "-5"}, "CTC"), ({"ctc": "ten"}, "CTC"), ({"ctc": ""}, "CTC"), ({"ctc": "9" * 20}, "CTC"),
    ({"designation": "  "}, "Designation"), ({"designation": "x" * 121}, "Designation"),
    ({"joining_date": day(0).isoformat()}, "Joining date"), ({"joining_date": day(-1).isoformat()}, "Joining date"),
    ({"joining_date": "soon"}, "joining date"), ({"expires_on": day(-1).isoformat()}, "Response deadline"),
    ({"expires_on": day(60).isoformat()}, "Response deadline"), ({"expires_on": day(61).isoformat()}, "Response deadline"),
    ({"expires_on": ""}, "response deadline")])
def test_ac09_invalid_terms_name_the_field_and_save_nothing(make, login, change, label):
    row = make.application(make.drive(status="CLOSED"), status="SELECTED")
    page = login(row.drive.opening.recruiter).post(f"/recruiter/applications/{row.id}/offer", data=terms(**change))
    flashed = re.findall(r'class="flash[^"]*"[^>]*>(.*?)<', page.get_data(as_text=True), re.S)
    assert page.status_code == 200 and any(label in f for f in flashed), flashed
    assert Offer.query.count() == Notification.query.count() == 0 and row.status == "SELECTED"


@pytest.mark.parametrize("change", [{"expires_on": day(0)}, {"expires_on": day(59)}, {"ctc": 1}, {"designation": "x" * 120},
                                    {"joining_date": day(1), "expires_on": day(0)}])
def test_ac09_limits_that_are_allowed(make, change):
    assert issued(make, **change).status == "ISSUED"


@pytest.mark.parametrize("status", ["APPLIED", "SHORTLISTED", "NOT_SHORTLISTED", "INTERVIEW_SCHEDULED", "NOT_SELECTED",
                                    "WITHDRAWN"])
def test_ac10_only_a_selected_candidate_gets_an_offer(make, login, status):
    row = make.application(make.drive(status="CLOSED"), status=status)
    client, url = login(row.drive.opening.recruiter), f"/recruiter/applications/{row.id}/offer"
    assert client.get(url).status_code == 302
    client.post(url, data=terms())
    assert Offer.query.count() == 0 and row.status == status


@pytest.mark.parametrize("name", ["आरती पाटील", "José Łukasz 🎓", "W" * 120, "**A** <b>B</b> (C) \\"])
def test_ac11_any_name_gives_a_letter(make, name):
    row = make.application(make.drive(status="CLOSED"), status="SELECTED")
    row.student.user.name = row.drive.opening.company.name = name
    db.session.commit()
    offer = service.save_offer(row.drive.opening.recruiter, row, "Engineer", 100, day(9), day(3), 0)
    assert offer.letter.startswith(b"%PDF-") and row.student.roll_no in letter_text(offer.letter)


# ---------- UC-07: respond ----------

def test_ac12_student_sees_the_terms_and_a_confirmation_dialog(make, login):
    offer = issued(make)
    client = login(offer.application.student.user)
    assert offer.code in client.get("/offers").get_data(as_text=True)
    page = client.get(f"/offers/{offer.id}").get_data(as_text=True)
    for part in ("Engineer", "1,200,000", "05 Mar 2027", "11 Jan 2027"):
        assert part in page
    assert page.count("<dialog") == 2 and len(re.findall(r'name="confirm"[^>]*required', page)) == 2


def test_ac13_accepting_places_the_student_and_tells_everyone(make, login):
    tpos, blocked = [make.user("TPO"), make.user("TPO")], make.user("TPO", status="PENDING")
    offer = issued(make)
    row = offer.application
    page = answer(login(row.student.user), offer)
    assert offer.status == row.status == "ACCEPTED" and offer.responded_at == NOW
    assert row.student.placement_status == "PLACED"
    assert [len(notices(u)) for u in (row.drive.opening.recruiter, *tpos, blocked)] == [1, 1, 1, 0]
    assert "receipt" in page and offer.code in page


def test_ac14_accepting_withdraws_pending_regular_applications_only(make):
    student = make.student()
    offer = issued(make, student)
    pending = [make.application(make.drive(status="CLOSED"), student, s) for s in PENDING[:4]]
    open_offers = [issued(make, student), issued(make, student)]
    open_offers[1].status = "EXPIRED"
    kept = [make.application(make.drive(status="CLOSED", category="DREAM"), student, s) for s in PENDING]
    kept += [make.application(make.drive(status="CLOSED"), student, s)
             for s in ("NOT_SHORTLISTED", "NOT_SELECTED", "DECLINED", "ACCEPTED")]
    someone_else = make.application(pending[0].drive)
    before = [a.status for a in kept]
    past = slot(make, pending[2], NOW - timedelta(days=1)).id
    future = slot(make, pending[2], NOW + timedelta(days=1), 2).id
    dream_slot = slot(make, kept[2], NOW + timedelta(days=2)).id
    db.session.expire_all()
    accept(offer)
    gone = pending + [o.application for o in open_offers]
    assert {a.status for a in gone} == {o.status for o in open_offers} == {"WITHDRAWN"}
    assert [a.status for a in kept] == before and someone_else.status == "APPLIED"
    assert [db.session.get(InterviewSlot, i) is not None for i in (past, future, dream_slot)] == [True, False, True]
    for a in gone:
        assert sum(a.code in n.subject for n in notices(a.drive.opening.recruiter)) == 1
    assert not any(notices(a.drive.opening.recruiter) for a in kept)


def test_ac14_dream_acceptance_also_withdraws_regular_applications(make):
    student = make.student()
    offer, other = issued(make, student, "DREAM"), make.application(make.drive(), student)
    accept(offer)
    assert other.status == "WITHDRAWN"


def test_ac14_room_of_a_withdrawn_candidate_is_free_again(make):
    student = make.student()
    offer = issued(make, student)
    slot(make, make.application(make.drive(status="CLOSED"), student, "INTERVIEW_SCHEDULED"), NOW + timedelta(days=2))
    drive = make.drive(status="CLOSED")
    make.application(drive, status="SHORTLISTED")
    details = (drive, 1, "HR", "Lab 1", NOW + timedelta(days=2), 30)
    with pytest.raises(ServiceError, match="booked"):
        interviews.preview(*details)
    accept(offer)
    assert interviews.schedule(*details)


def test_ac15_declining_tells_only_the_recruiter_and_changes_nothing_else(make, login):
    tpo, student = make.user("TPO"), make.student()
    offer, other = issued(make, student), issued(make, student)
    answer(login(student.user), offer, decision="decline")
    assert offer.status == offer.application.status == "DECLINED" and offer.responded_at == NOW
    assert len(notices(offer.application.drive.opening.recruiter)) == 1 and notices(tpo) == []
    assert student.placement_status == "UNPLACED" and (other.status, other.application.status) == ("ISSUED", "OFFERED")


def test_ac16_response_on_the_deadline_day_works(make, monkeypatch):
    offer = issued(make)
    monkeypatch.setattr(clock, "now", lambda: (NOW + timedelta(days=7)).replace(hour=23, minute=59))
    accept(offer)
    assert offer.status == "ACCEPTED"


@pytest.mark.parametrize("decision", ["accept", "decline"])
def test_ac16_response_after_the_deadline_marks_the_offer_expired(make, login, monkeypatch, decision):
    offer = issued(make)
    client = login(offer.application.student.user)
    monkeypatch.setattr(clock, "now", lambda: (NOW + timedelta(days=8)).replace(hour=0, minute=0))
    page = client.get(f"/offers/{offer.id}").get_data(as_text=True)
    assert "EXPIRED" in page and "<dialog" not in page and "EXPIRED" in client.get("/offers").get_data(as_text=True)
    db.session.expire_all()
    assert offer.status == "ISSUED"
    assert "expired" in answer(client, offer, decision=decision)
    db.session.expire_all()
    assert offer.status == "EXPIRED" and offer.application.status == "OFFERED" and offer.responded_at is None
    assert offer.application.student.placement_status == "UNPLACED"


def test_ac17_placed_student_can_accept_only_a_dream_offer(make, login):
    student = make.student()
    first, dream = issued(make, student), issued(make, student, "DREAM")
    accept(first)
    late = make.application(make.drive(status="CLOSED"), student, "OFFERED")
    regular = make.add(Offer(application=late, designation="E", ctc=1, joining_date=day(9), expires_on=day(3)))
    client = login(student.user)
    page = client.get(f"/offers/{regular.id}").get_data(as_text=True)
    assert "already placed" in page and 'value="accept"' not in page
    assert "already placed" in answer(client, regular)
    assert (regular.status, late.status) == ("ISSUED", "OFFERED")
    answer(client, dream)
    assert dream.status == first.status == first.application.status == "ACCEPTED"


@pytest.mark.parametrize("change", [{"confirm": ""}, {"confirm": "no"}, {"decision": "maybe"}, {"decision": ""},
                                    {"version": "0"}, {"version": "x"}, {"version": "2"}])
def test_ac18_incomplete_or_outdated_response_changes_nothing(make, login, change):
    offer = issued(make)
    before = Notification.query.count()
    answer(login(offer.application.student.user), offer, **change)
    assert (offer.status, offer.application.status, offer.responded_at) == ("ISSUED", "OFFERED", None)
    assert Notification.query.count() == before and offer.application.student.placement_status == "UNPLACED"


def test_ac18_terms_changed_while_the_student_was_reading(make, login):
    offer = issued(make)
    service.save_offer(offer.application.drive.opening.recruiter, offer.application, "Engineer", 1, day(60), day(7), 1)
    assert "changed this offer" in answer(login(offer.application.student.user), offer, version="1")
    assert offer.status == "ISSUED"


@pytest.mark.parametrize("first,second", [("accept", "decline"), ("decline", "accept"), ("accept", "accept")])
def test_ac18_offer_is_answered_only_once(make, login, first, second):
    offer = issued(make)
    client = login(offer.application.student.user)
    answer(client, offer, decision=first)
    status, count = offer.status, Notification.query.count()
    answer(client, offer, decision=second)
    assert offer.status == offer.application.status == status and Notification.query.count() == count


def test_ac19_failed_acceptance_changes_nothing(make, monkeypatch):
    student = make.student()
    offer, other = issued(make, student), make.application(make.drive(status="CLOSED"), student, "INTERVIEW_SCHEDULED")
    slot(make, other, NOW + timedelta(days=1))
    before, offer_id = Notification.query.count(), offer.id
    db.session.rollback()

    def fail():
        db.session.flush()
        raise RuntimeError("disk full")
    # A second context has its own session, which is discarded at the end like that of a web request.
    with current_app.app_context():
        with monkeypatch.context() as patch:
            patch.setattr(db.session, "commit", fail)
            with pytest.raises(RuntimeError):
                accept(db.session.get(Offer, offer_id))
    db.session.expire_all()
    assert (offer.status, offer.application.status, offer.responded_at) == ("ISSUED", "OFFERED", None)
    assert (student.placement_status, other.status) == ("UNPLACED", "INTERVIEW_SCHEDULED")
    assert InterviewSlot.query.count() == 1 and Notification.query.count() == before


# ---------- simultaneous requests ----------

@pytest.fixture
def race(tmp_path, make, monkeypatch):
    app = create_app({"SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'race.db'}", "SECRET_KEY": "t",
                      "UPLOAD_FOLDER": str(tmp_path)})

    # Runs each job in its own thread and returns the sorted answers. A pause after the check makes an overlap certain.
    def run(module, name, *jobs):
        real, results, barrier = getattr(module, name), [], threading.Barrier(len(jobs))

        def slow(*args):
            value = real(*args)
            time.sleep(0.4)
            return value
        monkeypatch.setattr(module, name, slow)

        def work(job):
            with app.app_context():
                barrier.wait()
                try:
                    job()
                    results.append("saved")
                except ServiceError:
                    results.append("refused")
                except Exception as e:
                    results.append(repr(e))
        threads = [threading.Thread(target=work, args=(j,)) for j in jobs]
        [t.start() for t in threads]
        [t.join() for t in threads]
        return sorted(results)
    with app.app_context():
        yield run
        db.session.remove()
        db.engine.dispose()


def test_ac20_two_acceptances_at_once_give_one(make, race):
    student = make.student()
    ids = [issued(make, student).id for _ in range(2)]
    db.session.remove()
    results = race(service, "blocked_by_placement", *[lambda i=i: accept(db.session.get(Offer, i)) for i in ids])
    assert results == ["refused", "saved"]
    assert sorted(o.status for o in Offer.query) == ["ACCEPTED", "WITHDRAWN"]


def test_ac10_two_issues_at_once_give_one_offer(make, race):
    row = make.application(make.drive(status="CLOSED"), status="SELECTED")
    row_id = row.id
    db.session.remove()

    def issue():
        a = db.session.get(Application, row_id)
        service.save_offer(a.drive.opening.recruiter, a, "E", 5, day(9), day(3), 0)
    assert race(service, "check_terms", issue, issue) == ["refused", "saved"]
    assert Offer.query.one().version == 1 and Notification.query.count() == 1


def test_ac25_applying_while_accepting_leaves_no_open_regular_application(make, race):
    student = make.student()
    offer_id, drive_id, student_id = issued(make, student).id, make.drive().id, student.id
    db.session.remove()

    def apply():
        s = db.session.get(StudentProfile, student_id)
        applications.apply(s, db.session.get(PlacementDrive, drive_id), s.resumes[0].id)
    results = race(applications, "unmet_criteria", lambda: accept(db.session.get(Offer, offer_id)), apply)
    assert results in (["refused", "saved"], ["saved", "saved"])
    assert db.session.get(StudentProfile, student_id).placement_status == "PLACED"
    assert Application.query.filter_by(drive_id=drive_id, status="APPLIED").count() == 0


# ---------- access ----------

def test_ac21_every_route_checks_login_role_and_owner(make, app, login):
    offer = issued(make)
    row = offer.application
    drive_url, letter = f"/drives/{row.drive_id}/offers", f"/offers/{offer.id}/letter"
    result, edit = f"/recruiter/applications/{row.id}/result", f"/recruiter/applications/{row.id}/offer"
    detail, reply = f"/offers/{offer.id}", f"/offers/{offer.id}/respond"
    routes = [("get", drive_url), ("post", result), ("get", edit), ("post", edit), ("get", "/offers"), ("get", detail),
              ("post", reply), ("get", letter)]
    #            drive result edit edit list detail respond letter
    expected = {"other recruiter": [404, 404, 404, 404, 403, 403, 403, 404],
                "other student": [403, 403, 403, 403, 200, 404, 404, 404],
                "tpo": [200, 403, 403, 403, 403, 403, 403, 200],
                "student": [403, 403, 403, 403, 200, 200, 302, 200],
                "recruiter": [200, 302, 200, 200, 403, 403, 403, 200]}
    people = {"other recruiter": make.recruiter(), "other student": make.student().user, "tpo": make.user("TPO"),
              "student": row.student.user, "recruiter": row.drive.opening.recruiter}
    visitor = app.test_client()
    for method, url in routes:
        reply_ = getattr(visitor, method)(url)
        assert reply_.status_code == 302 and "/login" in reply_.headers["Location"], url
    for who, user in people.items():
        client = login(user)
        assert [getattr(client, method)(url).status_code for method, url in routes] == expected[who], who
    assert (offer.status, offer.version) == ("ISSUED", 1)
    assert offer.code not in login(people["other student"]).get("/offers").get_data(as_text=True)


def test_ac21_tpo_page_has_no_forms(make, login):
    row = interviewed(make)
    page = login(make.user("TPO")).get(f"/drives/{row.drive_id}/offers").get_data(as_text=True)
    assert f"/recruiter/applications/{row.id}" not in page


def test_ac22_letter_download_is_the_stored_file(make, login):
    offer = issued(make)
    for user in (offer.application.student.user, offer.application.drive.opening.recruiter, make.user("TPO")):
        reply = login(user).get(f"/offers/{offer.id}/letter")
        assert reply.data == offer.letter and reply.mimetype == "application/pdf"


# ---------- existing services ----------

def test_ac23_round_with_a_result_cannot_be_moved(make):
    drive = make.drive(status="CLOSED")
    first, second = [make.application(drive, status="SHORTLISTED") for _ in range(2)]
    round_ = interviews.schedule(drive, 1, "HR", "Lab 1", NOW + timedelta(days=1), 30)
    first.status = "SELECTED"
    make.add(RoundResult(application=first, round_no=1, outcome="SELECTED"))
    with pytest.raises(ServiceError, match="results"):
        interviews.schedule(drive, 1, "HR", "Lab 1", NOW + timedelta(days=2), 30, round_)
    assert (first.status, second.status, len(round_.slots)) == ("SELECTED", "INTERVIEW_SCHEDULED", 2)


@pytest.mark.parametrize("started", [False, True])
def test_ac23_round_moves_without_the_withdrawn_candidate(make, monkeypatch, started):
    drive = make.drive(status="CLOSED")
    student = make.student()
    gone, stays = make.application(drive, student, "SHORTLISTED"), make.application(drive, status="SHORTLISTED")
    round_ = interviews.schedule(drive, 1, "HR", "Lab 1", NOW + timedelta(days=1), 30)
    if started:
        monkeypatch.setattr(clock, "now", lambda: NOW + timedelta(days=1, minutes=5))
    accept(issued(make, student))
    interviews.schedule(drive, 1, "HR", "Lab 1", NOW + timedelta(days=3), 30, round_)
    assert gone.status == "WITHDRAWN" and [s.application_id for s in round_.slots] == [stays.id]
    assert stays.status == "INTERVIEW_SCHEDULED"


def test_ac24_finished_candidates_get_no_slot_in_a_new_round(make):
    drive = make.drive(status="CLOSED")
    done = [make.application(drive, status=s) for s in ("NOT_SELECTED", "SELECTED", "WITHDRAWN", "OFFERED", "ACCEPTED",
                                                        "DECLINED")]
    before = [a.status for a in done]
    waiting = make.application(drive, status="INTERVIEW_SCHEDULED")
    round_ = interviews.schedule(drive, 2, "HR", "Lab 1", NOW + timedelta(days=1), 30)
    assert [s.application_id for s in round_.slots] == [waiting.id] and [a.status for a in done] == before


def test_ac25_after_acceptance_only_dream_drives_are_open(make, login):
    offer = issued(make)
    student = offer.application.student
    client = login(student.user)
    answer(client, offer)
    for category, count in (("REGULAR", 0), ("DREAM", 1)):
        drive = make.drive(category=category)
        client.post(f"/drives/{drive.id}/apply", data={"resume_id": student.resumes[0].id})
        assert Application.query.filter_by(drive_id=drive.id).count() == count


def test_ac26_a_lab_1_database_gets_the_new_tables_and_keeps_its_data(tmp_path, make):
    config = {"SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'lab1.db'}", "SECRET_KEY": "t",
              "UPLOAD_FOLDER": str(tmp_path)}
    old = create_app(config)
    with old.app_context():
        for table in ("offer", "round_result"):
            db.session.execute(db.text(f"DROP TABLE {table}"))
        db.session.commit()
        db.session.add(make.user("TPO", email="kept@vjti.ac.in"))
        db.session.commit()
        db.session.remove()
        db.engine.dispose()
    new = create_app(config)
    with new.app_context():
        assert {"offer", "round_result"} <= set(inspect(db.engine).get_table_names())
        assert db.session.execute(db.text("SELECT count(*) FROM user WHERE email='kept@vjti.ac.in'")).scalar() == 1
        assert issued(make).status == "ISSUED"
        db.session.remove()
        db.engine.dispose()


def test_ac18_offer_revised_and_accepted_at_once(make, race):
    offer = issued(make)
    offer_id = offer.id
    db.session.remove()

    def revise():
        o = db.session.get(Offer, offer_id)
        service.save_offer(o.application.drive.opening.recruiter, o.application, "New", 5, day(9), day(3), 1)
    results = race(service, "blocked_by_placement", revise,
                   lambda: service.respond(db.session.get(Offer, offer_id).application.student,
                                           db.session.get(Offer, offer_id), "accept", 1, True))
    assert results == ["refused", "saved"]
    offer = db.session.get(Offer, offer_id)
    assert (offer.status, offer.version, offer.ctc) in (("ACCEPTED", 1, 1200000), ("ISSUED", 2, 5))


def test_new_forms_are_refused_without_a_csrf_token(make, app, login):
    offer, waiting = issued(make), interviewed(make)
    student, recruiter = login(offer.application.student.user), login(waiting.drive.opening.recruiter)
    app.config["WTF_CSRF_ENABLED"] = True
    assert student.post(f"/offers/{offer.id}/respond", data={"decision": "accept", "version": "1", "confirm": "yes"}).status_code == 400
    assert recruiter.post(f"/recruiter/applications/{waiting.id}/result", data={"outcome": "SELECTED"}).status_code == 400
    assert offer.status == "ISSUED" and waiting.status == "INTERVIEW_SCHEDULED"


# ---------- after the review; R numbers are from docs/agents/05-review.md ----------

def audits():
    return [(e.actor_id, e.action) for e in AuditLog.query.order_by(AuditLog.id)]


@pytest.mark.parametrize("typed,printed", [
    ("Engineer \u2013 R&D", "Engineer - R&D"), ("Engineer \u2014 R&D", "Engineer - R&D"),
    ("\u201cLead\u201d Engineer\u2019s Aide", "\"Lead\" Engineer's Aide"), ("Caf\u00e9 Manager", "Caf\u00e9 Manager"),
    ("Engineer {nb}", "Engineer {nb}")])
def test_r1_preview_offer_and_letter_show_the_same_designation(make, login, typed, printed):
    row = make.application(make.drive(status="CLOSED"), status="SELECTED")
    client, url = login(row.drive.opening.recruiter), f"/recruiter/applications/{row.id}/offer"
    page = client.post(url, data=terms(action="preview", designation=typed)).get_data(as_text=True)
    assert printed in html.unescape(page)
    client.post(url, data=terms(designation=typed))
    offer = Offer.query.one()
    assert offer.designation == printed and printed in letter_text(offer.letter)


@pytest.mark.parametrize("action", ["preview", "confirm"])
@pytest.mark.parametrize("designation", ["\u0905\u092d\u093f\u092f\u0902\u0924\u093e", "Engineer \U0001f393", "Engineer\u200b",
                                         "Engineer\x07", "Soft\u00adware Engineer"])
def test_r1_designation_that_cannot_be_printed_is_refused(make, login, action, designation):
    row = make.application(make.drive(status="CLOSED"), status="SELECTED")
    page = login(row.drive.opening.recruiter).post(f"/recruiter/applications/{row.id}/offer",
                                                    data=terms(action=action, designation=designation))
    text = page.get_data(as_text=True)
    assert "Designation has characters" in text and "Confirm and send offer" not in text
    assert Offer.query.count() == Notification.query.count() == 0 and row.status == "SELECTED"


def test_r6_spaces_and_line_breaks_in_the_designation_are_cleaned(make):
    offer = issued(make, designation="  Data \r\n\t Engineer\u00a0 II ")
    assert offer.designation == "Data Engineer II" and "Data Engineer II" in letter_text(offer.letter)


def test_r2_r4_result_and_every_version_of_the_terms_are_in_the_audit_log(make):
    row = interviewed(make)
    recruiter = row.drive.opening.recruiter
    service.record_result(recruiter, row, "SELECTED")
    offer = service.save_offer(recruiter, row, "Engineer", 1200000, day(60), day(7), 0)
    service.save_offer(recruiter, row, "Engineer", 1800000, day(90), day(9), 1)
    db.session.rollback()
    result, issue, revision = audits()
    assert {result[0], issue[0], revision[0]} == {recruiter.id}
    assert "SELECTED" in result[1] and row.code in result[1]
    for text, version, ctc, joining, deadline in ((issue[1], 1, "1,200,000", day(60), day(7)),
                                                  (revision[1], 2, "1,800,000", day(90), day(9))):
        for part in (offer.code, f"version {version}", ctc, str(joining), str(deadline)):
            assert part in text, (part, text)
    assert "Revised" in revision[1] and "Revised" not in issue[1]


@pytest.mark.parametrize("decision,status", [("accept", "ACCEPTED"), ("decline", "DECLINED")])
def test_r2_r4_response_is_in_the_audit_log_with_its_version(make, decision, status):
    offer = issued(make)
    student = offer.application.student
    service.save_offer(offer.application.drive.opening.recruiter, offer.application, "Lead", 5, day(60), day(7), 1)
    service.respond(student, offer, decision, 2, True)
    db.session.rollback()
    actor, text = audits()[-1]
    assert actor == student.user_id and all(part in text for part in (offer.code, "version 2", status))


def test_r4_expiry_is_in_the_audit_log(make, monkeypatch):
    offer = issued(make)
    move_clock(monkeypatch, 8)
    with pytest.raises(ServiceError, match="expired"):
        accept(offer)
    db.session.rollback()
    actor, text = audits()[-1]
    assert actor == offer.application.student.user_id and offer.code in text and "EXPIRED" in text


def test_r3_r4_every_automatic_withdrawal_is_in_the_audit_log(make):
    student = make.student()
    accepted, other = issued(make, student), issued(make, student)
    applied = make.application(make.drive(), student)
    kept = make.application(make.drive(category="DREAM"), student)
    accept(accepted)
    db.session.rollback()
    log = [(actor, text) for actor, text in audits() if "WITHDRAWN" in text]
    assert len(log) == 2 and {actor for actor, _ in log} == {student.user_id}
    for row in (other.application, applied):
        text, = [t for _, t in log if row.code in t]
        assert accepted.code in text and (other.code in text) == (row is other.application)
    assert not any(kept.code in t for _, t in log)


def test_r5_new_drive_can_use_the_room_after_the_only_candidate_withdrew(make):
    student, tpo = make.student(), make.user("TPO")
    offer = issued(make, student)
    slot(make, make.application(make.drive(status="CLOSED"), student, "INTERVIEW_SCHEDULED"), NOW + timedelta(days=6))
    opening = make.opening(status="SUBMITTED")
    details = (tpo, opening, "REGULAR", day(6), day(2), "On campus", "Lab 1")
    with pytest.raises(ServiceError, match="already booked"):
        drives.publish(*details)
    accept(offer)
    assert drives.publish(*details).venue == "Lab 1"


def test_r6_two_results_at_once_give_one(make, race):
    row_id = interviewed(make).id
    db.session.remove()

    def save(outcome):
        a = db.session.get(Application, row_id)
        service.record_result(a.drive.opening.recruiter, a, outcome)
    assert race(service, "result_problem", lambda: save("SELECTED"), lambda: save("NOT_SELECTED")) == ["refused", "saved"]
    assert RoundResult.query.one().outcome == db.session.get(Application, row_id).status
    assert Notification.query.count() == AuditLog.query.count() == 1


def test_r6_placed_student_can_still_decline_a_regular_offer(make, login):
    offer = issued(make)
    student = offer.application.student
    student.placement_status = "PLACED"
    db.session.commit()
    client = login(student.user)
    assert 'value="decline"' in client.get(f"/offers/{offer.id}").get_data(as_text=True)
    answer(client, offer, decision="decline")
    assert offer.status == offer.application.status == "DECLINED" and student.placement_status == "PLACED"


def test_r7_page_leaves_out_students_who_withdrew_before_any_interview(make, login):
    drive = make.drive(status="CLOSED")
    never = make.application(drive, status="WITHDRAWN")
    client = login(drive.opening.recruiter)

    def page():
        return client.get(f"/drives/{drive.id}/offers").get_data(as_text=True)
    assert never.student.user.name not in page() and "No candidate has been called" in page()
    called, judged, offered = [make.application(drive, status="WITHDRAWN") for _ in range(3)]
    slot(make, called, NOW - timedelta(days=1))
    make.add(RoundResult(application=judged, round_no=1, outcome="SELECTED"))
    make.add(Offer(application=offered, designation="E", ctc=1, joining_date=day(9), expires_on=day(3), status="WITHDRAWN"))
    db.session.expire_all()
    text = page()
    assert [f"<td>{a.student.roll_no}</td>" in text for a in (never, called, judged, offered)] == [False, True, True, True]


@pytest.mark.parametrize("started", [False, True])
def test_r8_moving_a_round_without_candidates_names_the_real_reason(make, monkeypatch, started):
    drive, student = make.drive(status="CLOSED"), make.student()
    make.application(drive, student, "SHORTLISTED")
    round_ = interviews.schedule(drive, 1, "HR", "Lab 1", NOW + timedelta(days=1), 30)
    if started:
        monkeypatch.setattr(clock, "now", lambda: NOW + timedelta(days=1, minutes=5))
    accept(issued(make, student))
    with pytest.raises(ServiceError, match="have withdrawn"):
        interviews.schedule(drive, 1, "HR", "Lab 1", NOW + timedelta(days=3), 30, round_)
    with pytest.raises(ServiceError, match="Complete the shortlisting first"):
        interviews.schedule(drive, 2, "HR", "Lab 1", NOW + timedelta(days=3), 30)
