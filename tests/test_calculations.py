from utils.calculations import (
    calculate_room_amount,
    calculate_tax,
    calculate_final_amount,
)


class TestCalculations:

    def test_room_amount(self):
        result = calculate_room_amount(1000, 2)
        assert result == 2000

    def test_tax(self):
        result = calculate_tax(1000, 5)
        assert result == 50

    def test_final_amount(self):
        result = calculate_final_amount(1000, 100, 50, 0)
        assert result == 1150