import unittest

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "veridex"))
from display_labels import unique_labels


class UniqueLabelsTests(unittest.TestCase):
    def test_preserves_order_and_numbers_repeats(self):
        labels = ["Title", "Other", "Title", "Title"]
        self.assertEqual(
            unique_labels(labels),
            ["Title", "Other", "Title [2]", "Title [3]"],
        )

    def test_skips_existing_suffix_collisions(self):
        labels = ["Chart", "Chart", "Chart [2]", "Chart"]
        self.assertEqual(
            unique_labels(labels),
            ["Chart", "Chart [3]", "Chart [2]", "Chart [4]"],
        )

    def test_normalizes_whitespace_and_case(self):
        labels = ["  Figure   One  ", "figure one", "FIGURE ONE"]
        self.assertEqual(
            unique_labels(labels),
            ["  Figure   One  ", "figure one [2]", "FIGURE ONE [3]"],
        )

    def test_rejects_empty_and_non_string_labels(self):
        self.assertEqual(unique_labels([]), [])
        with self.assertRaises(ValueError):
            unique_labels(["ok", "   "])
        with self.assertRaises(TypeError):
            unique_labels(["ok", None])


if __name__ == "__main__":
    unittest.main()
