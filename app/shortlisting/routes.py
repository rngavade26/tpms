from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from ..errors import ServiceError
from ..extensions import db
from ..models import RECRUITER, JobOpening, PlacementDrive
from ..security import role_required
from . import service

bp = Blueprint("shortlisting", __name__, url_prefix="/recruiter/drives")


@bp.get("")
@role_required(RECRUITER)
def index():
    drives = PlacementDrive.query.join(JobOpening).filter(JobOpening.recruiter_id == g.user.id).all()
    return render_template("recruiter_drives.html", drives=drives)


@bp.route("/<int:drive_id>/shortlist", methods=["GET", "POST"])
@role_required(RECRUITER)
def shortlist(drive_id):
    drive = db.get_or_404(PlacementDrive, drive_id)
    if drive.opening.recruiter_id != g.user.id:
        abort(404)
    try:
        if request.method == "POST":
            yes, no = service.confirm(drive, request.form.getlist("selected", type=int),
                                      reject_all=request.form.get("reject_all") == "yes")
            flash(f"Shortlist saved: {yes} shortlisted, {no} not shortlisted. Applicants were notified.", "success")
            return redirect(url_for("shortlisting.shortlist", drive_id=drive_id))
        pending, chosen = service.pending_applications(drive), set()
        if request.args.get("min_cgpa") or request.args.get("max_backlogs"):
            try:
                min_cgpa = float(request.args.get("min_cgpa") or 0)
                max_backlogs = int(request.args.get("max_backlogs") or 0)
            except ValueError:
                raise ServiceError("Cutoffs must be numbers.")
            chosen = service.preselect(pending, min_cgpa, max_backlogs)
    except ServiceError as e:
        flash(str(e), "error")
        return redirect(url_for("shortlisting.index"))
    return render_template("shortlist.html", drive=drive, pending=pending, chosen=chosen)
