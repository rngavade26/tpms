from datetime import datetime

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from ..errors import ServiceError, show_errors
from ..extensions import db
from ..forms import near_date, whole_number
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
        with show_errors():
            day = near_date(f.get("date"), "interview date")
            try:
                starts_at = datetime.combine(day, datetime.strptime(f.get("time", ""), "%H:%M").time())
            except ValueError:
                raise ServiceError("Enter a valid start time.")
            round_no = whole_number(f.get("round_no"), "Round number", 1, 20)
            duration = whole_number(f.get("duration"), "Slot duration", 10, 120)
            details = (drive, round_no, f.get("kind"), f.get("venue", ""), starts_at, duration, interview)
            if f.get("action") == "confirm":
                service.schedule(*details)
                flash("Interview round saved. Call letters were sent.", "success")
                return redirect(url_for("interviews.schedule", drive_id=drive.id))
            plan = service.preview(*details)
    return render_template("interviews.html", drive=drive, interview=interview, plan=plan,
                           kinds=service.KINDS, people=service.candidates(drive))
