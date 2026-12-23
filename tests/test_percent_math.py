"""Tests for percent_math.invalid_percent_sums."""

import unittest

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "veridex"))

from percent_math import invalid_percent_sums


class InvalidPercentSumsTests(unittest.TestCase):
    def test_flags_incorrect_equations_and_preserves_original_text(self):
        text = "Check 10% + 20% = 35%, then 50% - 20% = 30% and 1%+1%=3%."
        self.assertEqual(
            invalid_percent_sums(text),
            ["10% + 20% = 35%", "1%+1%=3%"],
        )

    def test_accepts_correct_sums_differences_and_negative_results(self):
        for text in (
            "10% + 20% = 30%",
            "50% - 20% = 30%",
            "50% - 60% = -10%",
            "0.1% + 0.2% = 0.3%",
        ):
            with self.subTest(text=text):
                self.assertEqual(invalid_percent_sums(text), [])

    def test_handles_unicode_minus(self):
        self.assertEqual(
            invalid_percent_sums("20% \u2212 5% = 10%"),
            ["20% \u2212 5% = 10%"],
        )
        self.assertEqual(invalid_percent_sums("20% \u2212 5% = 15%"), [])

    def test_uses_exact_decimal_arithmetic(self):
        self.assertEqual(
            invalid_percent_sums("0.1% + 0.2% = 0.4%"),
            ["0.1% + 0.2% = 0.4%"],
        )
        self.assertEqual(invalid_percent_sums("1.25% - 0.50% = 0.75%"), [])
        self.assertEqual(
            invalid_percent_sums("1.25% - 0.50% = 0.70%"),
            ["1.25% - 0.50% = 0.70%"],
        )

    def test_handles_latex_escaped_percent(self):
        text = r"Wrong: 10\% + 20\% = 40\%; right: 10\% + 20\% = 30\%."
        self.assertEqual(
            invalid_percent_sums(text),
            [r"10\% + 20\% = 40\%"],
        )

    def test_ignores_mixed_units_and_longer_expressions(self):
        for text in (
            "10% + 20 = 30%",
            "10% + 20% = 30",
            "10% + 20% = 0.30",
            "10 + 20% = 30%",
            "1 + 10% + 20% = 40%",
            "10% + 20% + 30% = 60%",
            "10% + 20% = 30% + 0%",
        ):
            with self.subTest(text=text):
                self.assertEqual(invalid_percent_sums(text), [])

    def test_ignores_products_prose_and_relative_change_claims(self):
        for text in (
            "10% * 20% = 2%",
            "10% \u00d7 20% = 2%",
            "10% \u00b7 20% = 2%",
            "2 \u00d7 10% + 20% = 40%",
            "10% + 20% = 40% \u00d7 2",
            "Adding 10% and 20% gives 40%.",
            "Ten percent plus twenty percent is forty percent.",
            "10% + 20% = 32% relative increase",
            "Relative change: 10% + 20% = 32%",
            "10% + 20% = 32% (relative)",
            "10% + 20% = 32% more than the base",
            "10% + 20% = 32% of the total",
            "A 10% increase, then 10% + 20% = 32%.",
        ):
            with self.subTest(text=text):
                self.assertEqual(invalid_percent_sums(text), [])

    def test_flags_bad_equation_in_prose_that_is_not_relative(self):
        self.assertEqual(
            invalid_percent_sums("The relative error example is 10% + 20% = 40%."),
            ["10% + 20% = 40%"],
        )

    def test_reports_each_occurrence_and_handles_bullet_lines(self):
        self.assertEqual(
            invalid_percent_sums("10% + 20% = 40%. 10% + 20% = 40%."),
            ["10% + 20% = 40%", "10% + 20% = 40%"],
        )
        self.assertEqual(
            invalid_percent_sums("- 10% + 20% = 40%\n- \u221210% + 20% = 15%"),
            ["10% + 20% = 40%", "\u221210% + 20% = 15%"],
        )


if __name__ == "__main__":
    unittest.main()
