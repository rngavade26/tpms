import io

import pytest

from app.approvals import service as approvals
from app.errors import ServiceError
from app.extensions import db
from app.students import service

PDF = b"%PDF-1.4 demo"


def test_profile_change_needs_new_verification(make):
    student = make.student()
    service.save_profile(student, "Civil", "9.1", "0", "2027")
    assert student.status == "SUBMITTED" and student.cgpa == 9.1


@pytest.mark.parametrize("values", [("Law", "8", "0", "2027"), ("Civil", "nan", "0", "2027"),
                                    ("Civil", "10.1", "0", "2027"), ("Civil", "8", "-1", "2027"),
                                    ("Civil", "x", "0", "2027")])
def test_bad_profile_values_rejected(make, values):
    with pytest.raises(ServiceError):
        service.save_profile(make.student(), *values)


def test_tpo_verifies_or_rejects_with_reason(make):
    tpo, student = make.user("TPO"), make.student(status="SUBMITTED")
    with pytest.raises(ServiceError, match="reason"):
        approvals.review_student(tpo, student, 1, False)
    approvals.review_student(tpo, student, 1, False, "Wrong CGPA")
    assert (student.status, student.reject_reason) == ("REJECTED", "Wrong CGPA")
    with pytest.raises(ServiceError, match="not waiting"):
        approvals.review_student(tpo, student, 1, True)


@pytest.mark.parametrize("data,message", [(b"MZ not a pdf", "PDF"), (PDF + b"0" * service.MAX_RESUME, "2 MB")])
def test_bad_resume_rejected(make, data, message):
    with pytest.raises(ServiceError, match=message):
        service.add_resume(make.student(), "CV", io.BytesIO(data))


def test_resume_is_visible_only_to_the_right_people(make, login):
    recruiter, owner = make.recruiter(), make.student()
    service.add_resume(owner, "CV", io.BytesIO(PDF))
    resume = owner.resumes[-1]
    url = f"/resumes/{resume.id}"
    assert login(owner.user).get(url).data == PDF
    assert login(make.user("TPO")).get(url).status_code == 200
    assert login(make.student().user).get(url).status_code == 404
    client = login(recruiter)
    assert client.get(url).status_code == 404
    application = make.application(make.drive(recruiter), owner)
    application.resume = resume
    db.session.commit()
    assert client.get(url).status_code == 200
    assert login(make.recruiter()).get(url).status_code == 404
