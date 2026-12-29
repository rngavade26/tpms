from io import BytesIO

from flask import Blueprint, abort, flash, g, redirect, render_template, request, send_file, url_for

from ..applications.eligibility import blocked_by_placement
from ..errors import show_errors
from ..extensions import db
from ..forms import near_date, whole_number
from ..models import RECRUITER, STUDENT, TPO, Application, Offer, PlacementDrive
from ..security import role_required
from . import service

bp = Blueprint("offers", __name__)


def own_application(application_id):
    application = db.get_or_404(Application, application_id)
    if application.drive.opening.recruiter_id != g.user.id:
        abort(404)
    return application


def own_offer(offer_id):
    offer = db.get_or_404(Offer, offer_id)
    if offer.application.student_id != g.user.profile.id:
        abort(404)
    return offer


@bp.get("/drives/<int:drive_id>/offers")
@role_required(RECRUITER, TPO)
def drive(drive_id):
    row = db.get_or_404(PlacementDrive, drive_id)
    if g.user.role == RECRUITER and row.opening.recruiter_id != g.user.id:
        abort(404)
    people = [a for a in row.applications if a.status not in ("APPLIED", "SHORTLISTED", "NOT_SHORTLISTED")
              # Leaves out students who withdrew before any interview.
              and (a.status != "WITHDRAWN" or a.slots or a.result or a.offer)]
    return render_template("offers_drive.html", drive=row, people=people, outcomes=service.OUTCOMES,
                           result_problem=service.result_problem, offer_problem=service.offer_problem)


@bp.post("/recruiter/applications/<int:application_id>/result")
@role_required(RECRUITER)
def result(application_id):
    application = own_application(application_id)
    with show_errors():
        service.record_result(g.user, application, request.form.get("outcome"), request.form.get("remarks", ""))
        flash("Result saved. The student was notified.", "success")
    return redirect(url_for("offers.drive", drive_id=application.drive_id))


@bp.route("/recruiter/applications/<int:application_id>/offer", methods=["GET", "POST"])
@role_required(RECRUITER)
def edit(application_id):
    application = own_application(application_id)
    offer, terms = application.offer, None
    version = offer.version if offer else 0
    if request.method == "POST":
        f = request.form
        # The form keeps the version it was opened with, so an outdated page stays refused.
        version = f.get("version", type=int)
        with show_errors():
            details = (f.get("designation", ""), whole_number(f.get("ctc"), "CTC", 1, 1_000_000_000),
                       near_date(f.get("joining_date"), "joining date"),
                       near_date(f.get("expires_on"), "response deadline"), version)
            if f.get("action") == "confirm":
                saved = service.save_offer(g.user, application, *details)
                flash(f"Offer {saved.code} sent to the student.", "success")
                return redirect(url_for("offers.drive", drive_id=application.drive_id))
            terms = service.check_terms(application, *details)
    else:
        problem = service.offer_problem(application)
        if problem:
            flash(problem, "error")
            return redirect(url_for("offers.drive", drive_id=application.drive_id))
    return render_template("offer_form.html", a=application, offer=offer, terms=terms, version=version)


@bp.get("/offers")
@role_required(STUDENT)
def mine():
    rows = [a.offer for a in g.user.profile.applications if a.offer]
    return render_template("offers.html", rows=rows)


@bp.get("/offers/<int:offer_id>")
@role_required(STUDENT)
def detail(offer_id):
    offer = own_offer(offer_id)
    return render_template("offer.html", offer=offer, a=offer.application,
                           blocked=blocked_by_placement(g.user.profile, offer.application.drive))


@bp.post("/offers/<int:offer_id>/respond")
@role_required(STUDENT)
def respond(offer_id):
    offer, f = own_offer(offer_id), request.form
    with show_errors():
        service.respond(g.user.profile, offer, f.get("decision"), f.get("version", type=int), f.get("confirm") == "yes")
        flash(f"Offer {offer.code} {offer.status.lower()}.", "success")
    return redirect(url_for("offers.detail", offer_id=offer_id))


@bp.get("/offers/<int:offer_id>/letter")
@role_required()
def letter(offer_id):
    offer = db.get_or_404(Offer, offer_id)
    if not service.can_read_letter(g.user, offer):
        abort(404)
    return send_file(BytesIO(offer.letter), mimetype="application/pdf", as_attachment=True,
                     download_name=f"{offer.code}.pdf")
