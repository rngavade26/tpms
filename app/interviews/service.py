from datetime import timedelta

from sqlalchemy.exc import IntegrityError

from .. import clock
from ..errors import ServiceError
from ..extensions import db
from ..models import Interview, InterviewSlot, Notification

KINDS = ["Technical", "HR", "Aptitude"]


def candidates(drive):
    return [a for a in drive.applications if a.status in ("SHORTLISTED", "INTERVIEW_SCHEDULED")]


# Consecutive slots, one per candidate: [(application, start, end), ...]
def plan_slots(applications, starts_at, duration):
    step = timedelta(minutes=duration)
    return [(a, starts_at + i * step, starts_at + (i + 1) * step) for i, a in enumerate(applications)]


# Two time ranges overlap when each one starts before the other ends.
def find_conflict(plan, venue, ignore_id=None):
    first, last = plan[0][1], plan[-1][2]
    booked = InterviewSlot.query.join(Interview).filter(
        InterviewSlot.starts_at < last, InterviewSlot.ends_at > first,
        Interview.id != (ignore_id or 0)).all()
    for slot in booked:
        if slot.interview.venue.lower() == venue.lower():
            return f"{venue} is already booked from {slot.starts_at:%H:%M} to {slot.ends_at:%H:%M}."
        for application, start, end in plan:
            if application.student_id == slot.application.student_id and slot.starts_at < end and slot.ends_at > start:
                return (f"{application.student.user.name} has another interview from "
                        f"{slot.starts_at:%H:%M} to {slot.ends_at:%H:%M}.")
    return None


# Checks everything and returns the slots without saving them.
def preview(drive, round_no, kind, venue, starts_at, duration, interview=None):
    if drive.is_open:
        raise ServiceError("Close the drive before scheduling interviews.")
    people = [s.application for s in interview.slots] if interview else candidates(drive)
    if not people:
        raise ServiceError("No shortlisted candidates. Complete the shortlisting first.")
    if kind not in KINDS or not venue.strip() or round_no < 1:
        raise ServiceError("Round number, interview type and venue are required.")
    if not 10 <= duration <= 120:
        raise ServiceError("Slot duration must be 10 to 120 minutes.")
    if any(r.round_no == round_no and r is not interview for r in drive.interviews):
        raise ServiceError(f"Round {round_no} already exists for this drive.")
    if starts_at <= clock.now():
        raise ServiceError("The interview must start in the future.")
    plan = plan_slots(people, starts_at, duration)
    if plan[-1][2].date() != starts_at.date():
        raise ServiceError("The slots do not fit in one day. Start earlier or use shorter slots.")
    conflict = find_conflict(plan, venue.strip(), interview.id if interview else None)
    if conflict:
        raise ServiceError(f"Scheduling conflict: {conflict} Adjust the slot timings.")
    return plan


# Creates a round, or moves an existing one (alternative flow A1).
def schedule(drive, round_no, kind, venue, starts_at, duration, interview=None):
    plan = preview(drive, round_no, kind, venue, starts_at, duration, interview)
    moved = interview is not None
    if interview is None:
        interview = Interview(drive_id=drive.id)
    interview.round_no, interview.kind, interview.venue = round_no, kind, venue.strip()
    interview.starts_at, interview.duration = starts_at, duration
    db.session.add(interview)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        raise ServiceError(f"Round {round_no} already exists for this drive.")
    interview.slots = [InterviewSlot(application=a, starts_at=s, ends_at=e) for a, s, e in plan]
    for a, start, _end in plan:
        a.status = "INTERVIEW_SCHEDULED"
        db.session.add(Notification(
            user_id=a.student.user_id,
            subject=f"{'Revised interview' if moved else 'Interview call'}: {drive.opening.company.name}",
            body=f"Round {round_no} ({kind}) on {start:%d %b %Y} at {start:%H:%M}, {interview.venue}. "
                 "Bring your college ID and a printed resume."))
    db.session.commit()
    return interview
