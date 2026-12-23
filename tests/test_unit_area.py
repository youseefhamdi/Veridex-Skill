import unittest

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "veridex"))

from unit_area import area_verdict


class TestAreaVerdict(unittest.TestCase):
    def test_correct_equations(self):
        cases = [
            "1 m × 1 m = 1 m²",
            "2 cm * 3 cm = 0.0006 m^2",
            "2 cm * 3 cm = 6 cm²",
            "1 km * 1 km = 1000000 m^2",
            "1000 m * 1000 m = 1 km²",
            "1 m * 100 cm = 1 m^2",
            "100 cm * 100 cm = 1 m²",
            "10 mm * 10 mm = 0.0001 m^2",
            "1000 mm * 1000 mm = 1 m²",
            "0.1 m * 0.2 m = 0.02 m^2",
            "1.1 m * 1.1 m = 1.21 m²",
            "1.5 m × 2 m = 3 m²",
            ".5 m * 2 m = 1 m^2",
            " 1m×1m=1m² ",
            "0 m * 5 m = 0 m²",
        ]
        for text in cases:
            with self.subTest(text=text):
                self.assertIs(area_verdict(text), True)

    def test_incorrect_arithmetic(self):
        cases = [
            "2 m * 3 m = 5 m²",
            "1 m × 1 m = 10 cm²",
            "1 km * 1 km = 1000 m²",
            "1 m * 1 cm = 1 m^2",
            "2.5 cm * 4 cm = 1 m²",
            "0.1 m * 0.2 m = 0.0201 m²",
        ]
        for text in cases:
            with self.subTest(text=text):
                self.assertIs(area_verdict(text), False)

    def test_linear_right_hand_side_is_rejected(self):
        cases = [
            "2 m * 3 m = 6 m",
            "2 cm * 3 cm = 6 cm",
            "1 km * 1 km = 1000 km",
            "1 m × 1 m = 1 m ",
        ]
        for text in cases:
            with self.subTest(text=text):
                self.assertIs(area_verdict(text), False)

    def test_unsupported_forms(self):
        cases = [
            "",
            "   ",
            "area: 1 m * 1 m = 1 m²",
            "1 m * 1 m = 1 m² extra",
            "1 m + 1 m = 2 m²",
            "1 m x 1 m = 1 m²",
            "1 m * 1 m == 1 m²",
            "1 m² * 1 m = 1 m³",
            "1 M * 1 M = 1 M²",
            "1 m * 1 m = 1 M²",
            "1 m * 1 M = 1 m²",
            "1 m * 1 m = 1 m^3",
            "1 m * 1 m = 1 m2",
            "1e2 cm * 1e2 cm = 1 m²",
            "-1 m * -1 m = 1 m²",
            "+1 m * 1 m = 1 m²",
            "1 m * 1 m = 1 m^{2}",
            "1 m * 1 m = 1 m ^2",
            "(1 m) * (1 m) = 1 m²",
            "1 ft * 1 ft = 1 ft²",
            "1 m * 1 m = 1 m²\n1 m * 1 m = 1 m²",
        ]
        for text in cases:
            with self.subTest(text=text):
                self.assertIsNone(area_verdict(text))

    def test_non_string_is_unsupported(self):
        for value in (None, 42, b"1 m * 1 m = 1 m^2"):
            with self.subTest(value=value):
                self.assertIsNone(area_verdict(value))


if __name__ == "__main__":
    unittest.main()
