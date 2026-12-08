
from datetime import date


def validate_date_range(check_in, check_out):
    """
    Validate check-in and check-out dates.

    Expected format: YYYY-MM-DD
    Check-out must be after check-in.
    """

    if not isinstance(check_in, str) or not isinstance(check_out, str):
        raise ValueError("Dates must be provided as YYYY-MM-DD strings")

    try:
        start = date.fromisoformat(check_in)
        end = date.fromisoformat(check_out)

    except ValueError:
        raise ValueError("Date format must be YYYY-MM-DD")

    if end <= start:
        raise ValueError("Check-out must be after check-in")

    return True


def validate_quantity(quantity):
    """
    Validate service quantity.
    """

    if isinstance(quantity, bool) or not isinstance(quantity, int):
        raise ValueError("Quantity must be a valid integer")

    if quantity <= 0:
        raise ValueError("Quantity must be greater than zero")

    return True


def validate_positive_amount(amount):
    """
    Validate positive monetary amount.
    """

    if isinstance(amount, bool) or not isinstance(amount, (int, float)):
        raise ValueError("Amount must be a valid number")

    if amount < 0:
        raise ValueError("Amount cannot be negative")

    return True


def validate_phone(phone):
    """
    Basic phone number validation.
    """

    if not isinstance(phone, str):
        raise ValueError("Phone number must be text")

    cleaned_phone = phone.strip()

    if not cleaned_phone:
        raise ValueError("Phone number is required")

    if not cleaned_phone.replace("+", "").isdigit():
        raise ValueError("Phone number must contain only digits and optional +")

    if cleaned_phone.count("+") > 1 or (
        "+" in cleaned_phone and not cleaned_phone.startswith("+")
    ):
        raise ValueError("Invalid phone number format")

    digits = cleaned_phone.replace("+", "")

    if not 7 <= len(digits) <= 15:
        raise ValueError("Phone number must contain 7 to 15 digits")

    return True
