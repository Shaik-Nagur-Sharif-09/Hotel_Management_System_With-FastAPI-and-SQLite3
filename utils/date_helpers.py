
from datetime import date

from utils.validators import validate_date_range


def number_of_nights(check_in, check_out):
    """
    Calculate the number of nights between check-in and check-out.

    Expected date format: YYYY-MM-DD
    """

    validate_date_range(check_in, check_out)

    start = date.fromisoformat(check_in)
    end = date.fromisoformat(check_out)

    return (end - start).days
