from datetime import timedelta

from sqlalchemy.exc import IntegrityError

from .. import clock
from ..errors import ServiceError
from ..extensions import db, lock_for_write
from ..messages import audit, notify
from ..models import DEPARTMENTS, Interview, JobOpening, PlacementDrive, StudentProfile

NOTICE_DAYS = 3
CATEGORIES = ["REGULAR", "DREAM"]
ONLINE = "Online"
MODES = ["On campus", ONLINE]


# Used for a new proposal and for resubmitting one that the TPO sent back.
def save_opening(recruiter, data, opening=None):
    if recruiter.company is None or recruiter.company.status != "APPROVED":
        raise ServiceError("Your company is not approved yet.")
    if opening is not None and opening.status != "REVISION":
        raise ServiceError("Only a proposal sent back for revision can be changed.")
    if not data["title"] or not data["description"]:
        raise ServiceError("Role title and description are required.")
    if data["ctc"] <= 0 or data["openings"] <= 0:
        raise ServiceError("CTC and number of openings must be more than 0.")
    if not 0 <= data["min_cgpa"] <= 10 or data["max_backlogs"] < 0:
        raise ServiceError("Minimum CGPA must be 0 to 10 and backlogs 0 or more.")
    if not data["departments"] or not set(data["departments"]) <= set(DEPARTMENTS):
        raise ServiceError("Choose at least one department from the list.")
    if opening is None:
        opening = JobOpening(company_id=recruiter.company_id, recruiter_id=recruiter.id)
        db.session.add(opening)
    for key, value in data.items():
        setattr(opening, key, value)
    opening.status, opening.revision_note = "SUBMITTED", None
    db.session.commit()
    return opening


def request_revision(tpo, opening, note):
    if opening.status != "SUBMITTED":
        raise ServiceError("This proposal is not waiting for review.")
    if not note.strip():
        raise ServiceError("Tell the recruiter what to change.")
    opening.status, opening.revision_note = "REVISION", note.strip()[:300]
    notify(opening.recruiter_id, f"Revise proposal: {opening.title}", opening.revision_note)
    db.session.commit()


def publish(tpo, opening, category, drive_date, deadline, mode, venue):
    if opening.status != "SUBMITTED":
        raise ServiceError("This proposal is not waiting for review.")
    if category not in CATEGORIES or mode not in MODES or not venue.strip():
        raise ServiceError("Category, mode and venue are required.")
    today = clock.today()
    if drive_date < today + timedelta(days=NOTICE_DAYS):
        raise ServiceError(f"Drive date must be at least {NOTICE_DAYS} days from today.")
    if deadline < today or deadline >= drive_date:
        raise ServiceError("Application deadline must be today or later and before the drive date.")
    venue = venue.strip()
    if mode != ONLINE:
        lock_for_write()
        taken_by = room_taken(venue, drive_date)
        if taken_by:
            raise ServiceError(f"{venue} is already booked for {taken_by} on that date. Choose another slot.")
    drive = PlacementDrive(opening=opening, category=category, drive_date=drive_date,
                           deadline=deadline, mode=mode, venue=venue)
    opening.status = "ACCEPTED"
    db.session.add(drive)
    for student in matching_students(opening, category):
        notify(student.user_id, f"New drive: {opening.company.name}", f"{opening.title}. Apply by {deadline:%d %b %Y}.")
    audit(tpo.id, f"Published drive for {opening.company.name}")
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ServiceError("This proposal is already published.")
    return drive


# A room is used by drives and by interviews, so both are checked. Returns the company or None.
def room_taken(venue, day):
    drive = PlacementDrive.query.filter(
        PlacementDrive.drive_date == day, PlacementDrive.mode != ONLINE,
        db.func.lower(PlacementDrive.venue) == venue.lower()).first()
    if drive:
        return drive.opening.company.name
    interview = Interview.query.filter(
        db.func.date(Interview.starts_at) == day.isoformat(),
        # A round loses its slots when every candidate withdraws, and then it no longer needs the room.
        Interview.slots.any(),
        db.func.lower(Interview.venue) == venue.lower()).first()
    return interview.drive.opening.company.name if interview else None


# Students who are already placed can join only DREAM drives, so only those are announced to them.
def matching_students(opening, category):
    query = StudentProfile.query if category == "DREAM" else StudentProfile.query.filter_by(placement_status="UNPLACED")
    return query.filter(
        StudentProfile.status == "VERIFIED", StudentProfile.cgpa >= opening.min_cgpa,
        StudentProfile.backlogs <= opening.max_backlogs,
        StudentProfile.passing_year == opening.passing_year,
        StudentProfile.department.in_(opening.departments)).all()


def close(tpo, drive):
    if drive.status != "OPEN":
        raise ServiceError("This drive is already closed.")
    drive.status = "CLOSED"
    audit(tpo.id, f"Closed drive {drive.code}")
    db.session.commit()
