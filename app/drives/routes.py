from datetime import date

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from ..applications.eligibility import unmet_criteria
from ..errors import ServiceError
from ..extensions import db
from ..models import (DEPARTMENTS, RECRUITER, STUDENT, TPO, Application, JobOpening, PlacementDrive)
from ..security import role_required
from . import service

bp = Blueprint("drives", __name__)


def opening_form(f):
    try:
        return {
            "title": f.get("title", "").strip()[:120], "description": f.get("description", "").strip(),
            "ctc": int(f.get("ctc", "")), "openings": int(f.get("openings", "")),
            "min_cgpa": float(f.get("min_cgpa", "")), "max_backlogs": int(f.get("max_backlogs", "")),
            "passing_year": int(f.get("passing_year", "")), "departments": f.getlist("departments"),
        }
    except ValueError:
        raise ServiceError("CTC, openings, CGPA, backlogs and passing year must be numbers.")


@bp.get("/recruiter/openings")
@role_required(RECRUITER)
def my_openings():
    rows = JobOpening.query.filter_by(recruiter_id=g.user.id).order_by(JobOpening.id.desc()).all()
    return render_template("openings.html", rows=rows)


@bp.route("/recruiter/openings/new", methods=["GET", "POST"])
@bp.route("/recruiter/openings/<int:opening_id>/edit", methods=["GET", "POST"])
@role_required(RECRUITER)
def edit_opening(opening_id=None):
    opening = None
    if opening_id is not None:
        opening = db.get_or_404(JobOpening, opening_id)
        if opening.recruiter_id != g.user.id:
            abort(404)
    if request.method == "POST":
        try:
            service.save_opening(g.user, opening_form(request.form), opening)
            flash("Proposal submitted to the Training and Placement Cell.", "success")
            return redirect(url_for("drives.my_openings"))
        except ServiceError as e:
            flash(str(e), "error")
    return render_template("opening_form.html", opening=opening, departments=DEPARTMENTS)


@bp.get("/tpo/drives")
@role_required(TPO)
def manage():
    return render_template("tpo_drives.html",
                           proposals=JobOpening.query.filter_by(status="SUBMITTED").all(),
                           drives=PlacementDrive.query.order_by(PlacementDrive.id.desc()).all())


@bp.route("/tpo/openings/<int:opening_id>", methods=["GET", "POST"])
@role_required(TPO)
def review(opening_id):
    opening = db.get_or_404(JobOpening, opening_id)
    if request.method == "POST":
        f = request.form
        try:
            if f.get("action") == "revise":
                service.request_revision(g.user, opening, f.get("note", ""))
                flash("Proposal sent back to the recruiter.", "success")
            else:
                try:
                    drive_date = date.fromisoformat(f.get("drive_date", ""))
                    deadline = date.fromisoformat(f.get("deadline", ""))
                except ValueError:
                    raise ServiceError("Enter a valid drive date and deadline.")
                drive = service.publish(g.user, opening, f.get("category"), drive_date, deadline,
                                        f.get("mode"), f.get("venue", ""))
                flash(f"Drive {drive.code} published. Eligible students were notified.", "success")
            return redirect(url_for("drives.manage"))
        except ServiceError as e:
            flash(str(e), "error")
    return render_template("review_opening.html", opening=opening,
                           categories=service.CATEGORIES, modes=service.MODES)


@bp.post("/tpo/drives/<int:drive_id>/close")
@role_required(TPO)
def close(drive_id):
    try:
        service.close(g.user, db.get_or_404(PlacementDrive, drive_id))
        flash("Drive closed. The recruiter can shortlist now.", "success")
    except ServiceError as e:
        flash(str(e), "error")
    return redirect(url_for("drives.manage"))


@bp.get("/drives")
@role_required(STUDENT)
def browse():
    drives = [d for d in PlacementDrive.query.order_by(PlacementDrive.deadline).all() if d.is_open]
    applied = {a.drive_id for a in g.user.profile.applications}
    return render_template("drives.html", drives=drives, applied=applied)


@bp.get("/drives/<int:drive_id>")
@role_required(STUDENT)
def detail(drive_id):
    drive = db.get_or_404(PlacementDrive, drive_id)
    profile = g.user.profile
    return render_template("drive_detail.html", drive=drive, unmet=unmet_criteria(profile, drive),
                           application=Application.query.filter_by(student_id=profile.id, drive_id=drive.id).first())
