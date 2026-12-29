from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from ..errors import show_errors
from ..extensions import db
from ..models import TPO, Company, StudentProfile
from ..security import role_required
from . import service

bp = Blueprint("approvals", __name__, url_prefix="/tpo/approvals")


@bp.get("")
@role_required(TPO)
def index():
    return render_template("approvals.html",
                           students=StudentProfile.query.filter_by(status="SUBMITTED").all(),
                           companies=Company.query.filter_by(status="PENDING").all())


@bp.post("/students/<int:profile_id>")
@role_required(TPO)
def student(profile_id):
    profile = db.get_or_404(StudentProfile, profile_id)
    with show_errors():
        service.review_student(g.user, profile, request.form.get("version", type=int),
                               request.form.get("decision") == "approve", request.form.get("reason", ""))
        flash(f"{profile.user.name}: {profile.status}", "success")
    return redirect(url_for("approvals.index"))


@bp.post("/companies/<int:company_id>")
@role_required(TPO)
def company(company_id):
    row = db.get_or_404(Company, company_id)
    with show_errors():
        service.review_company(g.user, row, request.form.get("decision") == "approve")
        flash(f"{row.name}: {row.status}", "success")
    return redirect(url_for("approvals.index"))
