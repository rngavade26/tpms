# One place to read the time, so tests can move it.
from datetime import datetime


def now():
    return datetime.now()


def today():
    return now().date()
