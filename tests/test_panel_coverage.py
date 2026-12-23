import unittest

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "veridex"))
from panel_coverage import panel_gaps


class PanelCoverageTests(unittest.TestCase):
    def test_normalizes_ids_and_allows_extra_repeated_panels(self):
        expected = [" Alpha ", "Ｂｅｔａ", "Straße", "Gamma"]
        observed = ["alpha", "beta", "STRASSE", "extra", " ALPHA\n"]
        self.assertEqual(panel_gaps(expected, observed), ["Gamma"])

    def test_returns_missing_expected_ids_in_order(self):
        expected = ["One", "Two", "Three", "Four"]
        observed = (panel for panel in ["three", "one", "extra", "ONE"])
        self.assertEqual(panel_gaps(expected, observed), ["Two", "Four"])

    def test_rejects_invalid_expected(self):
        for expected in ("Alpha", ("Alpha",), ["Alpha", " ALPHA "], ["  "], [1]):
            with self.subTest(expected=expected), self.assertRaises(ValueError):
                panel_gaps(expected, [])

    def test_rejects_invalid_observed(self):
        for observed in ("Alpha", None, ["Alpha", 2], ["Alpha", "  "]):
            with self.subTest(observed=observed), self.assertRaises(ValueError):
                panel_gaps(["Alpha"], observed)


if __name__ == "__main__":
    unittest.main()
