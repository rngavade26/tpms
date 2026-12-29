# Walks through the pages from the proposal to the interview, one browser session per role.
from datetime import timedelta

from conftest import NOW

from app.models import Application


def day(n):
    return (NOW + timedelta(days=n)).date().isoformat()


def test_proposal_to_interview(make, login):
    student = make.student()
    tpo, recruiter, me = login(make.user("TPO")), login(make.recruiter()), login(student.user)

    def post(client, url, expect, **data):
        page = client.post(url, data=data, follow_redirects=True).get_data(as_text=True)
        assert expect in page, page

    post(recruiter, "/recruiter/openings/new", "Proposal submitted", title="Engineer", description="Work",
         ctc="1200000", openings="2", min_cgpa="7", max_backlogs="0", passing_year="2027", departments="Computer")
    post(tpo, "/tpo/openings/1", "sent back", action="revise", note="Raise CTC")
    assert "Raise CTC" in recruiter.get("/recruiter/openings/1/edit").get_data(as_text=True)
    post(recruiter, "/recruiter/openings/1/edit", "Proposal submitted", title="Engineer", description="Work",
         ctc="1500000", openings="2", min_cgpa="7", max_backlogs="0", passing_year="2027", departments="Computer")
    post(tpo, "/tpo/openings/1", "published", action="publish", category="REGULAR", mode="Online", venue="Hall A",
         deadline=day(5), drive_date=day(10))
    assert "15.00 LPA" in me.get("/drives").get_data(as_text=True)
    post(me, "/drives/1/apply", "APP-2027-0001", resume_id=student.resumes[0].id)
    assert "Shortlisting starts after" in recruiter.get("/recruiter/drives/1/shortlist", follow_redirects=True).get_data(as_text=True)
    post(tpo, "/tpo/drives/1/close", "Drive closed")
    assert "checked" in recruiter.get("/recruiter/drives/1/shortlist?min_cgpa=7&max_backlogs=0").get_data(as_text=True)
    post(recruiter, "/recruiter/drives/1/shortlist", "1 shortlisted", selected="1")
    form = {"round_no": "1", "kind": "HR", "venue": "Lab 1", "date": day(12), "time": "09:00", "duration": "30"}
    post(tpo, "/tpo/drives/1/interviews", "Planned slots", action="preview", **form)
    post(tpo, "/tpo/drives/1/interviews", "Call letters were sent", action="confirm", **form)
    assert "Lab 1" in me.get("/applications").get_data(as_text=True)
    assert "Interview call" in me.get("/notifications").get_data(as_text=True)
    assert Application.query.one().status == "INTERVIEW_SCHEDULED"
    assert me.get("/profile").status_code == me.get("/drives/1").status_code == 200
    assert tpo.get("/tpo/drives/1/interviews/1").status_code == tpo.get("/tpo/approvals").status_code == 200
