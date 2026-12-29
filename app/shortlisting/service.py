from ..errors import ServiceError
from ..extensions import db, lock_for_write
from ..messages import notify


def pending_applications(drive):
    if drive.is_open:
        raise ServiceError("Shortlisting starts after the application deadline.")
    return [a for a in drive.applications if a.status == "APPLIED"]


# Alternative flow A1: marks every applicant that passes the cutoffs.
def preselect(applications, min_cgpa, max_backlogs):
    return {a.id for a in applications
            if a.cgpa >= min_cgpa and a.backlogs <= max_backlogs}


# All applicants change in one commit, so a failure leaves none of them changed.
def confirm(drive, selected_ids, reject_all=False):
    lock_for_write()
    applications = pending_applications(drive)
    if not applications:
        raise ServiceError("There are no applications waiting for shortlisting.")
    selected = set(selected_ids)
    if not selected and not reject_all:
        raise ServiceError("Select at least one candidate, or tick that nobody qualifies.")
    if not selected <= {a.id for a in applications}:
        raise ServiceError("The selection contains a candidate who is not in this drive.")
    for a in applications:
        a.status = "SHORTLISTED" if a.id in selected else "NOT_SHORTLISTED"
        text = "You are shortlisted for interviews." if a.id in selected else "You are not shortlisted this time."
        notify(a.student.user_id, f"Shortlist result: {drive.opening.company.name}", text)
    db.session.commit()
    return len(selected), len(applications) - len(selected)
