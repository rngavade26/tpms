import click
from werkzeug.security import generate_password_hash

from .auth.service import check_password_policy, clean_email
from .extensions import db
from .models import TPO, User


# There is no public TPO registration page, so the first TPO account is made from the terminal.
@click.command("create-tpo")
@click.option("--name", prompt=True)
@click.option("--email", prompt=True)
@click.password_option()
def create_tpo(name, email, password):
    check_password_policy(password)
    db.session.add(User(name=name, email=clean_email(email), role=TPO, status="ACTIVE",
                        password_hash=generate_password_hash(password)))
    db.session.commit()
    click.echo("TPO account created.")
