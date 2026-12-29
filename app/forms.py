# Turns form text into numbers and dates that the database can hold.
from datetime import date, timedelta

from . import clock
from .errors import ServiceError


def whole_number(text, label, low, high):
    try:
        value = int(text or "")
    except ValueError:
        value = None
    if value is None or not low <= value <= high:
        raise ServiceError(f"{label} must be a whole number from {low} to {high}.")
    return value


def cgpa_value(text):
    try:
        value = float(text or "")
    except ValueError:
        value = -1
    # Written so that NaN also fails the check.
    if not 0 <= value <= 10:
        raise ServiceError("CGPA must be a number from 0 to 10.")
    return value


def near_date(text, label):
    try:
        value = date.fromisoformat(text or "")
    except ValueError:
        raise ServiceError(f"Enter a valid {label}.")
    if abs(value - clock.today()) > timedelta(days=366):
        raise ServiceError(f"The {label} must be within one year from today.")
    return value
