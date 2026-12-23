import unittest

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "veridex"))
from crop_quality import assess_crop


class AssessCropTests(unittest.TestCase):
    def test_flags_in_stable_order(self):
        self.assertEqual(
            assess_crop((0, 0, 10, 1000), 10, 1000),
            ["near_full_page", "tiny_crop", "touches_edge"],
        )

    def test_near_full_page_without_edge_or_tiny(self):
        self.assertEqual(assess_crop([1, 1, 99, 99], 100, 100), ["near_full_page"])

    def test_tiny_crop_without_other_flags(self):
        self.assertEqual(assess_crop([40, 40, 60, 200], 200, 300), ["tiny_crop"])

    def test_invalid_inputs_raise_value_error(self):
        invalid = [
            ([0, 0, 10, 10], True, 100),
            ([0, 0, 10, 10], 0, 100),
            ((0, 0, 0, 10), 100, 100),
            ([0, 0, 10, 10, 1], 100, 100),
            ([0, 0, 10.0, 10], 100, 100),
            ([0, 0, 101, 10], 100, 100),
            ({0, 1, 2, 3}, 100, 100),
        ]
        for box, width, height in invalid:
            with self.subTest(box=box, width=width, height=height):
                with self.assertRaises(ValueError):
                    assess_crop(box, width, height)


if __name__ == "__main__":
    unittest.main()
