
from datetime import date
from math import isfinite
import re


def validate_date_range(check_in_date, check_out_date):
    try:
        check_in = date.fromisoformat(check_in_date)
        check_out = date.fromisoformat(check_out_date)
    except (TypeError, ValueError):
        raise ValueError("Dates must be in YYYY-MM-DD format")

    if check_out <= check_in:
        raise ValueError(
            "Check-out date must be after check-in date"
        )

    return True


def validate_quantity(quantity):
    if isinstance(quantity, bool) or not isinstance(quantity, int):
        raise ValueError("Quantity must be an integer")

    if quantity <= 0:
        raise ValueError("Quantity must be greater than zero")

    return True


def validate_positive_amount(amount):
    if isinstance(amount, bool):
        raise ValueError("Amount must be a number")

    try:
        amount = float(amount)
    except (TypeError, ValueError):
        raise ValueError("Amount must be a valid number")

    if not isfinite(amount) or amount <= 0:
        raise ValueError("Amount must be greater than zero")

    return True


def validate_phone(phone):
    if not isinstance(phone, str):
        raise ValueError("Phone number must be text")

    if not re.fullmatch(r"[6-9]\d{9}", phone):
        raise ValueError("Enter a valid 10-digit Indian phone number")

    return True
