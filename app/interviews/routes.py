from datetime import datetime

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from ..errors import ServiceError
from ..extensions import db
from ..models import TPO, Interview, PlacementDrive
from ..security import role_required
from . import service

bp = Blueprint("interviews", __name__, url_prefix="/tpo/drives/<int:drive_id>/interviews")


@bp.route("", methods=["GET", "POST"])
@bp.route("/<int:interview_id>", methods=["GET", "POST"])
@role_required(TPO)
def schedule(drive_id, interview_id=None):
    drive = db.get_or_404(PlacementDrive, drive_id)
    interview = db.get_or_404(Interview, interview_id) if interview_id else None
    if interview and interview.drive_id != drive.id:
        abort(404)
    plan = None
    if request.method == "POST":
        f = request.form
        try:
            try:
                starts_at = datetime.fromisoformat(f"{f.get('date', '')}T{f.get('time', '')}")
                round_no, duration = int(f.get("round_no", "")), int(f.get("duration", ""))
            except ValueError:
                raise ServiceError("Enter a valid round number, date, start time and duration.")
            details = (drive, round_no, f.get("kind"), f.get("venue", ""), starts_at, duration, interview)
            if f.get("action") == "confirm":
                service.schedule(*details)
                flash("Interview round saved. Call letters were sent.", "success")
                return redirect(url_for("interviews.schedule", drive_id=drive.id))
            plan = service.preview(*details)
        except ServiceError as e:
            flash(str(e), "error")
    return render_template("interviews.html", drive=drive, interview=interview, plan=plan,
                           kinds=service.KINDS, people=service.candidates(drive))
