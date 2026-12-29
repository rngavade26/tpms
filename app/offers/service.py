from .. import clock
from ..applications.eligibility import blocked_by_placement
from ..errors import ServiceError
from ..extensions import db, lock_for_write
from ..messages import audit, notify
from ..models import RECRUITER, STUDENT, TPO, Offer, RoundResult, User
from .letter import build_letter, printable

OUTCOMES = ["SELECTED", "NOT_SELECTED"]
DECISIONS = {"accept": "ACCEPTED", "decline": "DECLINED"}
# Applications that can still lead to a job. Accepting an offer ends them.
PENDING = ["APPLIED", "SHORTLISTED", "INTERVIEW_SCHEDULED", "SELECTED", "OFFERED"]
# Long dashes and curly quotes, common in text pasted from Word, and their plain forms.
PLAIN = str.maketrans({**dict.fromkeys("\u2010\u2011\u2012\u2013\u2014\u2015\u2212", "-"),
                       **dict.fromkeys("\u2018\u2019\u201a\u201b", "'"), **dict.fromkeys("\u201c\u201d\u201e\u201f", '"')})


# Returns why a result cannot be recorded yet, or None.
def result_problem(application):
    if application.status != "INTERVIEW_SCHEDULED":
        return "This candidate is not waiting for an interview result."
    if not application.slots:
        return "This candidate has no interview slot."
    if any(s.ends_at > clock.now() for s in application.slots):
        return "The interviews of this candidate are not finished."
    return None


def record_result(recruiter, application, outcome, remarks=""):
    lock_for_write()
    problem = result_problem(application)
    if problem:
        raise ServiceError(problem)
    if outcome not in OUTCOMES:
        raise ServiceError("Choose SELECTED or NOT SELECTED.")
    db.session.add(RoundResult(application=application, round_no=application.slots[-1].interview.round_no,
                               outcome=outcome, remarks=remarks.strip()[:300] or None))
    application.status = outcome
    text = "You are selected. An offer will follow." if outcome == "SELECTED" else "You are not selected this time."
    notify(application.student.user_id, f"Interview result: {application.drive.opening.company.name}", text)
    audit(recruiter.id, f"Result {outcome} for {application.code}")
    db.session.commit()


# Returns why an offer cannot be issued or revised, or None.
def offer_problem(application):
    offer = application.offer
    if offer and offer.status not in ("ISSUED", "EXPIRED"):
        return f"This offer is already {offer.status.lower()} and cannot be changed."
    if application.status != ("OFFERED" if offer else "SELECTED"):
        return "Only a selected candidate can get an offer."
    if blocked_by_placement(application.student, application.drive):
        return "Placement policy: this candidate is already placed and can get offers only from DREAM drives."
    return None


# Used by the preview and again when saving. Returns the terms as they will be stored.
def check_terms(application, designation, ctc, joining_date, expires_on, version):
    problem = offer_problem(application)
    if problem:
        raise ServiceError(problem)
    if version != (application.offer.version if application.offer else 0):
        raise ServiceError("This offer was saved after you opened the page. Open it again to see the current terms.")
    # Line breaks inside the text would break the layout of the letter.
    designation = " ".join(designation.translate(PLAIN).split())
    if not designation or len(designation) > 120:
        raise ServiceError("Designation is required and can have at most 120 characters.")
    # The letter must show exactly what the recruiter confirmed, so nothing may be replaced there.
    if not designation.isprintable() or printable(designation) != designation:
        raise ServiceError("Designation has characters that the letter cannot print. Use plain English letters and symbols.")
    if ctc < 1:
        raise ServiceError("CTC must be more than 0.")
    if joining_date <= clock.today():
        raise ServiceError("Joining date must be after today.")
    if not clock.today() <= expires_on < joining_date:
        raise ServiceError("Response deadline must be today or later and before the joining date.")
    return {"designation": designation, "ctc": ctc, "joining_date": joining_date, "expires_on": expires_on}


# Issues a new offer, or revises the existing one (alternative flow A1).
def save_offer(recruiter, application, designation, ctc, joining_date, expires_on, version):
    lock_for_write()
    terms = check_terms(application, designation, ctc, joining_date, expires_on, version)
    offer, subject = application.offer, "Revised offer"
    if offer is None:
        offer, subject = Offer(application=application, **terms), "Offer"
        db.session.add(offer)
    else:
        for key, value in terms.items():
            setattr(offer, key, value)
        offer.version += 1
    offer.status, application.status = "ISSUED", "OFFERED"
    # The letter prints the reference, which needs the id of the row.
    db.session.flush()
    offer.letter = build_letter(offer)
    notify(application.student.user_id, f"{subject}: {application.drive.opening.company.name}",
           f"{offer.code}, {offer.designation}. Respond in My offers by {offer.expires_on:%d %b %Y}.")
    # A revision overwrites the row and the letter, so the log keeps the pay and dates of every version.
    audit(recruiter.id, f"{subject} {offer.code} version {offer.version}: INR {offer.ctc:,}, "
                        f"joining {offer.joining_date}, respond by {offer.expires_on}")
    db.session.commit()
    return offer


def respond(student, offer, decision, version, confirmed):
    lock_for_write()
    if offer.status != "ISSUED":
        raise ServiceError(f"This offer is already {offer.status.lower()}.")
    if version != offer.version:
        raise ServiceError("The recruiter changed this offer after you opened the page. Read the new terms.")
    if decision not in DECISIONS:
        raise ServiceError("Choose accept or decline.")
    if not confirmed:
        raise ServiceError("Tick the box to confirm your decision.")
    if offer.shown_status == "EXPIRED":
        offer.status = "EXPIRED"
        audit(student.user_id, f"Offer {offer.code} EXPIRED")
        db.session.commit()
        raise ServiceError(f"This offer expired on {offer.expires_on:%d %b %Y}.")
    application = offer.application
    if decision == "accept" and blocked_by_placement(student, application.drive):
        raise ServiceError("You are already placed, so you can accept only DREAM offers.")

    offer.status = application.status = DECISIONS[decision]
    offer.responded_at = clock.now()
    readers = [application.drive.opening.recruiter_id]
    if decision == "accept":
        student.placement_status = "PLACED"
        withdraw_others(student, application)
        readers += [u.id for u in User.query.filter_by(role=TPO, status="ACTIVE")]
    for user_id in readers:
        notify(user_id, f"Offer {offer.code} {offer.status.lower()}",
               f"{student.user.name}, {student.roll_no}: {offer.designation}, {application.drive.opening.company.name}.")
    audit(student.user_id, f"Offer {offer.code} version {offer.version} {offer.status}")
    db.session.commit()


# The caller commits, so these changes are saved only with the acceptance.
def withdraw_others(student, accepted):
    for a in student.applications:
        if a is accepted or a.drive.category != "REGULAR" or a.status not in PENDING:
            continue
        a.status = "WITHDRAWN"
        if a.offer:
            a.offer.status = "WITHDRAWN"
        # Frees the room and the interviewer's time.
        for slot in a.slots:
            if slot.starts_at > clock.now():
                db.session.delete(slot)
        notify(a.drive.opening.recruiter_id, f"Application {a.code} withdrawn",
               f"{student.user.name}, {student.roll_no} accepted another offer.")
        audit(student.user_id, f"Application {a.code}{f' and offer {a.offer.code}' if a.offer else ''} WITHDRAWN "
                               f"after accepting {accepted.offer.code}")


def can_read_letter(user, offer):
    if user.role == STUDENT:
        return offer.application.student_id == user.profile.id
    if user.role == RECRUITER:
        return offer.application.drive.opening.recruiter_id == user.id
    return user.role == TPO
