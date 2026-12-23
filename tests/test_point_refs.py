import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "veridex"))
import unittest

from point_refs import affected_task


class AffectedTaskTests(unittest.TestCase):
    def test_matches_whole_segment(self):
        self.assertTrue(affected_task("clause/W2/3", ["W2"]))
        self.assertTrue(affected_task("challenge/S1/N1", {"N1"}))
        self.assertTrue(affected_task("challenge/S1/N1", ("S1",)))

    def test_rejects_partial_matches(self):
        self.assertFalse(affected_task("clause/W20/3", {"W2"}))
        self.assertFalse(affected_task("clause/W2/3", {"W20"}))
        self.assertFalse(affected_task("challenge/S1/N10", {"N1"}))
        self.assertFalse(affected_task("clause/W2x/3", {"W2"}))

    def test_supports_nested_path_identifiers(self):
        self.assertTrue(affected_task("challenge/S1/N1", {"S1/N1"}))
        self.assertTrue(affected_task("clause/W2/3", ["clause/W2/3"]))
        self.assertFalse(affected_task("clause/W20/3", {"W2/3"}))
        self.assertFalse(affected_task("clause/W2/30", {"W2/3"}))

    def test_trims_whitespace_and_accepts_single_identifier(self):
        self.assertTrue(affected_task("clause / W2 / 3", {" W2 "}))
        self.assertTrue(affected_task("clause/W2/3", "W2"))

    def test_empty_inputs_and_generator(self):
        self.assertFalse(affected_task("", {"W2"}))
        self.assertFalse(affected_task("clause/W2/3", []))
        points = (p for p in ("N1",))
        self.assertTrue(affected_task("challenge/S1/N1", points))


if __name__ == "__main__":
    unittest.main()
