import unittest

from utils.date_helpers import number_of_nights


class DateTests(unittest.TestCase):

    def test_number_of_nights(self):
        result = number_of_nights("2026-10-01", "2026-10-04")
        self.assertEqual(result, 3)


if __name__ == "__main__":
    unittest.main()