from flask import (Blueprint, abort, current_app, flash, g, redirect, render_template, request,
                   session, url_for)

from ..errors import ServiceError
from ..models import Notification
from ..security import role_required
from . import service

bp = Blueprint("auth", __name__)


def activation_link(token):
    return url_for("auth.activate", token=token, _external=True)


@bp.get("/")
def home():
    if g.user is None:
        return redirect(url_for("auth.login"))
    return render_template("dashboard.html")


@bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        f = request.form
        try:
            if f.get("password") != f.get("confirm"):
                raise ServiceError("The two passwords do not match.")
            service.register_student(f.get("name", ""), f.get("roll_no", ""), f.get("email", ""),
                                     f.get("password", ""), activation_link)
            flash("Account created. Open the activation link sent to your institute email.", "success")
            return redirect(url_for("auth.login"))
        except ServiceError as e:
            flash(str(e), "error")
    return render_template("register.html")


@bp.route("/register/recruiter", methods=["GET", "POST"])
def register_recruiter():
    if request.method == "POST":
        f = request.form
        try:
            if f.get("password") != f.get("confirm"):
                raise ServiceError("The two passwords do not match.")
            service.register_recruiter(f.get("name", ""), f.get("email", ""), f.get("password", ""),
                                       f.get("company", ""), f.get("industry", ""))
            flash("Company registered. You can log in after the TPO approves it.", "success")
            return redirect(url_for("auth.login"))
        except ServiceError as e:
            flash(str(e), "error")
    return render_template("register_recruiter.html")


@bp.get("/activate/<token>")
def activate(token):
    try:
        service.activate(token)
        flash("Email verified. Your account is active.", "success")
    except ServiceError as e:
        flash(str(e), "error")
    return redirect(url_for("auth.login"))


@bp.post("/resend-activation")
def resend():
    service.resend_activation(request.form.get("email", ""), activation_link)
    # Same answer in every case, so the form does not reveal which emails exist.
    flash("If the account is waiting for activation, a new link has been sent.", "success")
    return redirect(url_for("auth.login"))


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        try:
            user = service.login(request.form.get("email", ""), request.form.get("password", ""))
            session.clear()
            session["user_id"] = user.id
            return redirect(url_for("auth.home"))
        except ServiceError as e:
            flash(str(e), "error")
    return render_template("login.html")


@bp.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("auth.login"))


@bp.get("/notifications")
@role_required()
def notifications():
    rows = Notification.query.filter_by(user_id=g.user.id).order_by(Notification.id.desc()).all()
    return render_template("notifications.html", rows=rows, title="My notifications")


# Stands in for a mail server. Shows every message, so it exists only in development mode.
@bp.get("/dev/outbox")
def outbox():
    if not current_app.config["DEV_OUTBOX"]:
        abort(404)
    rows = Notification.query.order_by(Notification.id.desc()).limit(50).all()
    return render_template("notifications.html", rows=rows, title="Local email outbox (development only)")
