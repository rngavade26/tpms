from flask import (Blueprint, abort, current_app, flash, g, redirect, render_template, request,
                   send_from_directory, url_for)

from ..errors import show_errors
from ..extensions import db
from ..models import DEPARTMENTS, STUDENT, Resume
from ..security import role_required
from . import service

bp = Blueprint("students", __name__)


@bp.route("/profile", methods=["GET", "POST"])
@role_required(STUDENT)
def profile():
    if request.method == "POST":
        f = request.form
        with show_errors():
            service.save_profile(g.user.profile, f.get("department"), f.get("cgpa", ""),
                                 f.get("backlogs", ""), f.get("passing_year", ""))
            flash("Profile sent to the TPO for verification.", "success")
            return redirect(url_for("students.profile"))
    return render_template("profile.html", profile=g.user.profile, departments=DEPARTMENTS)


@bp.post("/profile/resumes")
@role_required(STUDENT)
def add_resume():
    with show_errors():
        service.add_resume(g.user.profile, request.form.get("title", ""), request.files.get("file"))
        flash("Resume uploaded.", "success")
    return redirect(url_for("students.profile"))


@bp.get("/resumes/<int:resume_id>")
@role_required()
def resume(resume_id):
    row = db.get_or_404(Resume, resume_id)
    if not service.can_read_resume(g.user, row):
        abort(404)
    return send_from_directory(current_app.config["UPLOAD_FOLDER"], row.stored_name,
                               as_attachment=True, download_name=f"{row.student.roll_no}_resume.pdf")
