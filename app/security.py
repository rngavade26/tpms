# Authorization: who is logged in, and which roles may open a page.
from functools import wraps

from flask import abort, flash, g, redirect, session, url_for

from .extensions import db
from .models import User


def load_user():
    user = db.session.get(User, session["user_id"]) if "user_id" in session else None
    # A user who is no longer ACTIVE loses access at the next request, not at the next login.
    g.user = user if user and user.status == "ACTIVE" else None


def role_required(*roles):
    def wrap(view):
        @wraps(view)
        def guarded(*args, **kwargs):
            if g.user is None:
                flash("Please log in first.", "error")
                return redirect(url_for("auth.login"))
            if roles and g.user.role not in roles:
                abort(403)
            return view(*args, **kwargs)
        return guarded
    return wrap


def init_app(app):
    app.before_request(load_user)
    app.context_processor(lambda: {"user": g.get("user")})
    app.jinja_env.filters["lpa"] = lambda rupees: f"{rupees / 100000:.2f} LPA"
