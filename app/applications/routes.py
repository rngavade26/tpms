from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from ..errors import ServiceError
from ..extensions import db
from ..models import STUDENT, Application, PlacementDrive
from ..security import role_required
from . import service
from .eligibility import unmet_criteria

bp = Blueprint("applications", __name__)


@bp.route("/drives/<int:drive_id>/apply", methods=["GET", "POST"])
@role_required(STUDENT)
def apply(drive_id):
    drive = db.get_or_404(PlacementDrive, drive_id)
    if request.method == "POST":
        try:
            row = service.apply(g.user.profile, drive, request.form.get("resume_id", type=int))
            flash("Application submitted.", "success")
            return redirect(url_for("applications.slip", application_id=row.id))
        except ServiceError as e:
            flash(str(e), "error")
            return redirect(url_for("drives.detail", drive_id=drive_id))
    if unmet_criteria(g.user.profile, drive):
        return redirect(url_for("drives.detail", drive_id=drive_id))
    return render_template("apply.html", drive=drive, profile=g.user.profile)


@bp.get("/applications")
@role_required(STUDENT)
def mine():
    return render_template("applications.html", rows=g.user.profile.applications)


@bp.get("/applications/<int:application_id>")
@role_required(STUDENT)
def slip(application_id):
    row = db.get_or_404(Application, application_id)
    if row.student_id != g.user.profile.id:
        abort(404)
    return render_template("slip.html", a=row)
