from contextlib import contextmanager

from flask import flash


# Raised by a service when a business rule is broken. The message is shown to the user.
class ServiceError(Exception):
    pass


# Used in routes: a broken rule becomes a message and the code after the block runs.
@contextmanager
def show_errors():
    try:
        yield
    except ServiceError as e:
        flash(str(e), "error")
