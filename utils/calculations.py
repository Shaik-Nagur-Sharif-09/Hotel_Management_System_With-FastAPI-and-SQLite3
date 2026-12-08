
from utils.validators import validate_positive_amount


def calculate_room_amount(price, nights):
    """
    Calculate total room charges.
    """

    validate_positive_amount(price)

    if isinstance(nights, bool) or not isinstance(nights, int):
        raise ValueError("Nights must be a valid integer")

    if nights <= 0:
        raise ValueError("Nights must be greater than zero")

    return round(price * nights, 2)


def calculate_tax(amount, tax_percent):
    """
    Calculate tax amount based on percentage.
    """

    validate_positive_amount(amount)
    validate_positive_amount(tax_percent)

    if tax_percent > 100:
        raise ValueError("Tax percentage cannot exceed 100")

    return round(amount * tax_percent / 100, 2)


def calculate_final_amount(
    room_amount,
    service_amount,
    tax_amount,
    discount
):
    """
    Calculate final bill amount.
    """

    validate_positive_amount(room_amount)
    validate_positive_amount(service_amount)
    validate_positive_amount(tax_amount)
    validate_positive_amount(discount)

    subtotal = room_amount + service_amount

    if discount > subtotal + tax_amount:
        raise ValueError("Discount cannot exceed the total amount")

    total = subtotal + tax_amount - discount

    return round(total, 2)
