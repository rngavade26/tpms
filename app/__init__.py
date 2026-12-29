import os
import secrets
from pathlib import Path

from flask import Flask, render_template
from sqlalchemy import event
from sqlalchemy.engine import Engine
from werkzeug.routing import IntegerConverter

from .extensions import csrf, db


# SQLite ignores foreign keys unless each connection turns them on.
@event.listens_for(Engine, "connect")
def enable_foreign_keys(connection, _record):
    connection.execute("PRAGMA foreign_keys=ON")


# An id too large for the database cannot exist, so the page is simply not found.
class IdConverter(IntegerConverter):
    def __init__(self, url_map, max=2**31 - 1, **kwargs):
        super().__init__(url_map, max=max, **kwargs)


# Sessions must survive a restart, so the generated key is kept in the ignored instance folder.
def load_secret_key(folder):
    path = Path(folder) / "secret_key"
    if not path.exists():
        path.write_text(secrets.token_hex(32))
    return path.read_text()


def create_app(config=None):
    app = Flask(__name__, instance_relative_config=True)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    app.config.update(
        SQLALCHEMY_DATABASE_URI="sqlite:///tpms.db",
        INSTITUTE_DOMAIN="vjti.ac.in",
        UPLOAD_FOLDER=str(Path(app.instance_path) / "resumes"),
        MAX_CONTENT_LENGTH=2 * 1024 * 1024 + 64 * 1024,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("TPMS_HTTPS") == "1",
        # Activation links are built from the request host, so only known hosts are accepted.
        TRUSTED_HOSTS=os.environ.get("TPMS_HOSTS", "127.0.0.1,localhost").split(","),
        DEV_OUTBOX=os.environ.get("TPMS_DEV") == "1",
    )
    app.config.update(config or {})
    if not app.config.get("SECRET_KEY"):
        app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY") or load_secret_key(app.instance_path)
    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)

    app.url_map.converters["int"] = IdConverter
    db.init_app(app)
    csrf.init_app(app)

    from . import applications, approvals, auth, drives, interviews, offers, security, shortlisting, students
    security.init_app(app)
    for package in (auth, approvals, students, drives, applications, shortlisting, interviews, offers):
        app.register_blueprint(package.bp)

    messages = {
        403: ("Access denied", "Your role does not allow this page."),
        404: ("Page not found", "The record does not exist or is not visible to you."),
        413: ("File too large", "A resume can be at most 2 MB."),
    }
    for code, (title, text) in messages.items():
        app.register_error_handler(
            code, lambda _e, c=code, t=title, x=text: (render_template("error.html", code=c, title=t, text=x), c))

    from .cli import create_tpo
    app.cli.add_command(create_tpo)
    with app.app_context():
        db.create_all()
    return app
