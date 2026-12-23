import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "veridex"))
import unittest

from unit_notation import canonical_unit


class CanonicalUnitTests(unittest.TestCase):
    def test_micro_sign_becomes_greek_mu(self):
        self.assertEqual(canonical_unit("\u00b5m"), "\u03bcm")
        self.assertNotEqual(canonical_unit("\u00b5m"), "\u00b5m")
        self.assertEqual(canonical_unit("\u03bcm"), "\u03bcm")
        self.assertEqual(canonical_unit("um"), "um")  # ASCII u is not micro

    def test_slash_spacing_normalized(self):
        for raw in ("m / s", "m/ s", "m /s", "  m / s  "):
            with self.subTest(raw=raw):
                self.assertEqual(canonical_unit(raw), "m/s")

    def test_caret_spacing_normalized(self):
        self.assertEqual(canonical_unit("s ^ 2"), "s^2")
        self.assertEqual(canonical_unit("s^ 2"), "s^2")
        self.assertEqual(canonical_unit("s ^-1"), "s^-1")
        self.assertEqual(canonical_unit("m ^ 2 / s ^ 2"), "m^2/s^2")

    def test_superscripts_two_and_three(self):
        self.assertEqual(canonical_unit("m\u00b2"), "m^2")
        self.assertEqual(canonical_unit("m/s\u00b3"), "m/s^3")
        self.assertEqual(canonical_unit("\u00b5m\u00b2/s\u00b2"), "\u03bcm^2/s^2")
        self.assertEqual(canonical_unit("kg m\u00b2 / s\u00b3"), "kg m^2/s^3")

    def test_preserves_si_case(self):
        self.assertEqual(canonical_unit("mW"), "mW")
        self.assertEqual(canonical_unit("MW"), "MW")
        self.assertEqual(canonical_unit("Hz"), "Hz")
        self.assertEqual(canonical_unit("Pa"), "Pa")
        self.assertNotEqual(canonical_unit("mS"), canonical_unit("ms"))
        self.assertNotEqual(canonical_unit("S"), canonical_unit("s"))  # siemens vs second

    def test_does_not_conflate_or_rewrite_unknown_text(self):
        self.assertEqual(canonical_unit("widgets"), "widgets")
        self.assertEqual(canonical_unit("m2"), "m2")  # not guessed as m^2
        self.assertEqual(canonical_unit("m^2"), "m^2")
        self.assertNotEqual(canonical_unit("m2"), canonical_unit("m^2"))
        self.assertNotEqual(canonical_unit("ms"), canonical_unit("m s"))
        self.assertEqual(canonical_unit("m / widget"), "m/widget")
        self.assertEqual(canonical_unit("m\u00b2 widgets"), "m^2 widgets")

    def test_micro_forms_are_same_unit(self):
        self.assertEqual(canonical_unit("\u00b5s"), canonical_unit("\u03bcs"))
        self.assertNotEqual(canonical_unit("\u00b5s"), canonical_unit("us"))

    def test_idempotent_and_non_string(self):
        samples = ["\u00b5m / s \u00b2", "  mW ", "kg m\u00b2 / s\u00b3", "widgets"]
        for sample in samples:
            once = canonical_unit(sample)
            with self.subTest(sample=sample):
                self.assertEqual(canonical_unit(once), once)
        with self.assertRaises(TypeError):
            canonical_unit(None)  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
