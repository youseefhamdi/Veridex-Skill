import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "veridex"))
import unittest
from negation import trend_negated

class TrendNegatedTests(unittest.TestCase):
    def check(self, expected, *prefixes):
        for prefix in prefixes:
            with self.subTest(prefix=prefix):
                self.assertIs(trend_negated(prefix), expected)

    def test_required_patterns(self):
        self.check(True, "There is no evidence of", "The trial showed no significant",
                   "The study fails to show", "We could not establish")

    def test_unnegated_and_empty(self):
        self.check(False, "", "The data show", "There is clear evidence of",
                   "A significant", "A little evidence of")

    def test_clause_boundaries(self):
        self.check(False, "No evidence of a rise; however, the",
                   "Although no evidence of a rise, the", "No evidence was found, but the",
                   "No evidence was found. The", "No evidence was found: the")
        self.check(True, "No evidence of a rise, however, of")

    def test_double_negatives(self):
        self.check(False, "There is not no evidence of",
                   "It is not true that there is no evidence of",
                   "This is not without evidence of", "The model cannot fail to show",
                   "The model never fails to show", "This is not unlikely to show",
                   "This is not uncommon", "This is not insignificant")

    def test_forms_and_positive_idioms(self):
        self.check(True, "There isn't any", "The model can’t establish",
                   "The trial didn't show any", "It is unable to establish",
                   "We failed to show", "Evidence is lacking for", "The result rules out")
        self.check(False, "not only", "no doubt", "without doubt", "nothing but",
                   "not surprisingly")
        self.check(True, "not only failed to show")

    def test_coordination(self):
        self.check(True, "no evidence and no significant",
                   "Neither the model nor the data show", "no evidence nor any sign of")

if __name__ == "__main__":
    unittest.main()
