import pytest
from sqlalchemy.exc import IntegrityError

from app.applications import service
from app.applications.eligibility import unmet_criteria
from app.errors import ServiceError
from app.models import Application


def test_eligible_student_applies(make):
    student, drive = make.student(), make.drive()
    row = service.apply(student, drive, student.resumes[0].id)
    assert row.status == "APPLIED" and row.code == "APP-2027-0001"


# The limits themselves are allowed: CGPA 7.0 and 0 backlogs.
def test_exact_limits_are_eligible(make):
    assert unmet_criteria(make.student(cgpa=7.0, backlogs=0), make.drive()) == []


@pytest.mark.parametrize("change,word", [
    ({"cgpa": 6.99}, "CGPA"), ({"cgpa": None}, "CGPA"), ({"backlogs": 1}, "Backlogs"),
    ({"department": "Civil"}, "Department"), ({"passing_year": 2028}, "Passing year"),
    ({"status": "SUBMITTED"}, "not verified"), ({"placement_status": "PLACED"}, "already placed")])
def test_each_unmet_rule_blocks_application(make, change, word):
    student, drive = make.student(**change), make.drive()
    unmet = unmet_criteria(student, drive)
    assert len(unmet) == 1 and word in unmet[0]
    with pytest.raises(ServiceError, match=word):
        service.apply(student, drive, student.resumes[0].id)
    assert Application.query.count() == 0


def test_all_unmet_rules_are_reported_together(make):
    assert len(unmet_criteria(make.student(cgpa=5, backlogs=3, department="Civil"), make.drive())) == 3


def test_placed_student_may_apply_to_dream_drive(make):
    assert unmet_criteria(make.student(placement_status="PLACED"), make.drive(category="DREAM")) == []


def test_closed_drive_refuses_application(make):
    student = make.student()
    with pytest.raises(ServiceError, match="closed"):
        service.apply(student, make.drive(status="CLOSED"), student.resumes[0].id)


def test_duplicate_application_refused_by_service_and_database(make):
    student, drive = make.student(), make.drive()
    service.apply(student, drive, student.resumes[0].id)
    with pytest.raises(ServiceError, match="already applied"):
        service.apply(student, drive, student.resumes[0].id)
    with pytest.raises(IntegrityError):
        make.application(drive, student)


def test_another_students_resume_cannot_be_used(make):
    with pytest.raises(ServiceError, match="your uploaded resumes"):
        service.apply(make.student(), make.drive(), make.student().resumes[0].id)


def test_slip_is_private(make, login):
    row = make.application(make.drive())
    assert row.code.encode() in login(row.student.user).get(f"/applications/{row.id}").data
    assert login(make.student().user).get(f"/applications/{row.id}").status_code == 404


def test_apply_through_the_pages(make, login):
    student, drive = make.student(), make.drive()
    client = login(student.user)
    assert b"Submit application" in client.get(f"/drives/{drive.id}/apply").data
    page = client.post(f"/drives/{drive.id}/apply", data={"resume_id": student.resumes[0].id}, follow_redirects=True)
    assert b"Application acknowledgement" in page.data
