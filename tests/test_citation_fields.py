import unittest
from collections import UserDict

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "veridex"))

from citation_fields import compare_reference

FIELDS = ("doi", "title", "year", "authors", "version", "volume", "issue", "pages", "article_number", "journal")
ALL_UNKNOWN = {field: "unknown" for field in FIELDS}


class CompareReferenceTests(unittest.TestCase):
    def test_missing_fields_are_unknown(self):
        full = {
            "doi": "10.1234/abc",
            "title": "A Title",
            "year": 2020,
            "authors": ["Ada Lovelace"],
            "version": "1.0",
        }
        self.assertEqual(compare_reference({}, full), ALL_UNKNOWN)
        self.assertEqual(compare_reference(full, {}), ALL_UNKNOWN)
        self.assertEqual(compare_reference({}, {}), ALL_UNKNOWN)

        result = compare_reference(
            {"doi": "10.1234/abc", "title": "A Title"},
            {"year": 2020, "authors": ["Ada Lovelace"], "version": "1.0"},
        )
        self.assertEqual(result, ALL_UNKNOWN)

        partial = compare_reference(
            {"title": "A Title", "year": None},
            {"title": "A Title", "year": 2020},
        )
        self.assertEqual(partial["title"], "matched")
        self.assertEqual(partial["year"], "unknown")

    def test_non_mapping_inputs_return_all_unknown(self):
        full = {"title": "A Title"}
        for expected, observed in [
            (None, full),
            (full, None),
            (full, "not a mapping"),
            ([], full),
            (full, 42),
        ]:
            with self.subTest(expected=expected, observed=observed):
                self.assertEqual(compare_reference(expected, observed), ALL_UNKNOWN)

    def test_mapping_subclasses_are_accepted(self):
        result = compare_reference(
            UserDict({"title": "  A Title! "}),
            UserDict({"title": "a title"}),
        )
        self.assertEqual(result["title"], "matched")

    def test_doi_normalization_and_aliases(self):
        pairs = [
            ("https://doi.org/10.1234/AbC", "doi:10.1234/abc"),
            ("http://dx.doi.org/10.1234/abc", "10.1234/ABC"),
            ("DOI: 10.1234/abc", "https://doi.org/10.1234%2Fabc"),
            ("doi.org/10.1234/abc", " 10.1234/AbC "),
            ("https://www.doi.org/10.1234/abc", "10.1234/abc"),
        ]
        for expected, observed in pairs:
            with self.subTest(expected=expected, observed=observed):
                result = compare_reference({"doi": expected}, {"DOI": observed})
                self.assertEqual(result["doi"], "matched")

        result = compare_reference({"DOI": "10.1234/abc"}, {"doi": "10.1234/abc"})
        self.assertEqual(result["doi"], "matched")

    def test_doi_conflicts_and_malformed_values(self):
        result = compare_reference(
            {"doi": "10.1234/abc"},
            {"doi": "10.1234/abd"},
        )
        self.assertEqual(result["doi"], "conflict")

        for bad in (
            "not-a-doi",
            "10.12/too-short",
            "10.1234/",
            "",
            "   ",
            None,
            123,
            ["10.1234/abc"],
        ):
            with self.subTest(bad=bad):
                result = compare_reference(
                    {"doi": "10.1234/abc"},
                    {"doi": bad},
                )
                self.assertEqual(result["doi"], "unknown")

        both_bad = compare_reference(
            {"doi": "doi:"},
            {"DOI": "https://example.org/10.1234/abc"},
        )
        self.assertEqual(both_bad["doi"], "unknown")

    def test_same_doi_does_not_validate_content(self):
        expected = {
            "doi": "https://doi.org/10.5555/ABC",
            "title": "Original Title",
            "year": 2020,
            "authors": ["Ada Lovelace"],
            "version": "1.0",
        }
        observed = {
            "DOI": "10.5555/abc",
            "title": "Different Title",
            "year": 2021,
            "authors": ["Grace Hopper"],
            "version": "2.0",
        }
        expected_result = {field: "unknown" for field in FIELDS}
        expected_result.update(
            doi="matched", title="conflict", year="conflict",
            authors="conflict", version="conflict",
        )
        self.assertEqual(compare_reference(expected, observed), expected_result)

        partial = compare_reference(
            {"doi": "10.5555/abc", "title": "A Title"},
            {"doi": "10.5555/abc"},
        )
        self.assertEqual(partial["doi"], "matched")
        self.assertEqual(partial["title"], "unknown")
        self.assertEqual(partial["year"], "unknown")

    def test_title_normalization(self):
        pairs = [
            (
                "  The   Café: A State-of-the-Art Study! ",
                "the cafe a state of the art study",
            ),
            ("Don’t Panic — A Guide", "Don't panic a guide"),
            ("Łódź & Søren", "Lodz Soren"),
            ("A\tTitle\nWith   Space", "a title with space"),
        ]
        for expected, observed in pairs:
            with self.subTest(expected=expected, observed=observed):
                result = compare_reference(
                    {"title": expected},
                    {"title": observed},
                )
                self.assertEqual(result["title"], "matched")

    def test_title_conflicts_and_unknowns(self):
        result = compare_reference(
            {"title": "A Study of Cats"},
            {"title": "A Study of Dogs"},
        )
        self.assertEqual(result["title"], "conflict")

        for bad in ("", "   ", "!!! ---", None, 123, ["A Title"]):
            with self.subTest(bad=bad):
                result = compare_reference(
                    {"title": "Valid Title"},
                    {"title": bad},
                )
                self.assertEqual(result["title"], "unknown")

    def test_year_matching_conflicts_and_unknowns(self):
        self.assertEqual(
            compare_reference({"year": 2020}, {"year": "2020"})["year"],
            "matched",
        )
        self.assertEqual(
            compare_reference({"year": " 1999 "}, {"year": 1999})["year"],
            "matched",
        )
        self.assertEqual(
            compare_reference({"year": 2020}, {"year": 2021})["year"],
            "conflict",
        )

        for bad in ("2020a", "20", "   ", None, 2020.0, True, ["2020"]):
            with self.subTest(bad=bad):
                result = compare_reference(
                    {"year": 2020},
                    {"year": bad},
                )
                self.assertEqual(result["year"], "unknown")

    def test_authors_matching_across_formats(self):
        cases = [
            (
                ["Ada Lovelace", "José García"],
                [
                    {"family": "Lovelace", "given": "Ada"},
                    {"family": "Garcia", "given": "Jose"},
                ],
            ),
            (["García, José"], [{"family": "Garcia", "given": "Jose"}]),
            (["John Smith"], [{"family": "Smith"}]),
            (["O'Connor, John"], [{"family": "OConnor", "given": "John"}]),
            (
                ["Johannes van der Waals"],
                [{"family": "van der Waals", "given": "Johannes"}],
            ),
            (["Johannes van der Waals"], [{"family": "van der Waals"}]),
            (["Plato"], ["Plato"]),
        ]
        for expected, observed in cases:
            with self.subTest(expected=expected, observed=observed):
                result = compare_reference(
                    {"authors": expected},
                    {"authors": observed},
                )
                self.assertEqual(result["authors"], "matched")

    def test_author_conflicts(self):
        conflict_cases = [
            (["John Smith"], ["Jane Smith"]),
            (
                ["Ada Lovelace", "Grace Hopper"],
                ["Grace Hopper", "Ada Lovelace"],
            ),
            (["Ada Lovelace"], ["Ada Lovelace", "Grace Hopper"]),
            (["Ada Lovelace"], [{"family": "Byron", "given": "Ada"}]),
        ]
        for expected, observed in conflict_cases:
            with self.subTest(expected=expected, observed=observed):
                result = compare_reference(
                    {"authors": expected},
                    {"authors": observed},
                )
                self.assertEqual(result["authors"], "conflict")

    def test_malformed_authors_are_unknown(self):
        for bad in (
            None,
            "",
            "Ada Lovelace",
            [],
            ["Ada Lovelace", None],
            [""],
            [{}],
            [{"name": "Ada Lovelace"}],
            [{"family": 3}],
            [{"family": "Smith", "given": 42}],
        ):
            with self.subTest(bad=bad):
                result = compare_reference(
                    {"authors": ["Ada Lovelace"]},
                    {"authors": bad},
                )
                self.assertEqual(result["authors"], "unknown")

    def test_version_matching_conflicts_and_unknowns(self):
        self.assertEqual(
            compare_reference({"version": " v1.0 "}, {"version": "V1.0"})["version"],
            "matched",
        )
        self.assertEqual(
            compare_reference({"version": 2}, {"version": "2"})["version"],
            "matched",
        )
        self.assertEqual(
            compare_reference({"version": "1.0"}, {"version": "1.0.1"})["version"],
            "conflict",
        )
        self.assertEqual(
            compare_reference({"version": "1.0"}, {"version": "2.0"})["version"],
            "conflict",
        )

        for bad in ("", "   ", None, True, ["1.0"], {}, float("nan")):
            with self.subTest(bad=bad):
                result = compare_reference(
                    {"version": "1.0"},
                    {"version": bad},
                )
                self.assertEqual(result["version"], "unknown")

    def test_partial_metadata_mixed_result(self):
        expected = {
            "DOI": "https://doi.org/10.5555/ABC",
            "title": "  Café: A Study! ",
            "year": 2020,
            "authors": ["José García"],
            "version": "1.0",
        }
        observed = {
            "doi": "doi:10.5555/abc",
            "title": "cafe a study",
            "year": 2021,
            "authors": [{"family": "Garcia"}],
            "version": "2.0",
        }
        result = compare_reference(expected, observed)
        expected_result = {field: "unknown" for field in FIELDS}
        expected_result.update(
            doi="matched", title="matched", year="conflict",
            authors="matched", version="conflict",
        )
        self.assertEqual(result, expected_result)
        self.assertEqual(list(result), list(FIELDS))

    def test_malformed_metadata_returns_unknown_without_raising(self):
        expected = {
            "doi": None,
            "title": 123,
            "year": [],
            "authors": "Ada Lovelace",
            "version": {},
        }
        observed = {
            "doi": "10.1234/abc",
            "title": "Title",
            "year": 2020,
            "authors": ["Ada Lovelace"],
            "version": "1.0",
        }
        result = compare_reference(expected, observed)
        self.assertEqual(result, ALL_UNKNOWN)

    def test_extended_reference_fields_match_and_conflict(self):
        expected = {
            "volume": "12",
            "issue": "3",
            "pages": "1309\u20131319",
            "article_number": "101880T",
            "journal": "Journal of Tests",
        }
        observed = {
            "volume": " 12 ",
            "issue": "03",
            "page": "1309-1319",
            "article-number": "101880T",
            "container-title": ["Journal of Tests"],
        }
        result = compare_reference(expected, observed)
        self.assertEqual(result["volume"], "matched")
        self.assertEqual(result["pages"], "matched")
        self.assertEqual(result["article_number"], "matched")
        self.assertEqual(result["issue"], "matched")
        self.assertEqual(result["journal"], "matched")

        swapped = compare_reference(
            {"authors": ["Ada Lovelace", "Grace Hopper"]},
            {"authors": ["Grace Hopper", "Ada Lovelace"]},
        )
        self.assertEqual(swapped["authors"], "conflict")
        self.assertEqual(compare_reference(
            {"pages": "1309-1319"}, {"pages": "1444-1449"})["pages"], "conflict")
        self.assertEqual(compare_reference(
            {"article_number": "101880T"}, {"article_number": "1018807"})["article_number"], "conflict")
        self.assertEqual(compare_reference(
            {"volume": "12"}, {"volume": None})["volume"], "unknown")

    def test_missing_extended_fields_are_unknown(self):
        result = compare_reference({"volume": "12", "journal": ["Nature"]},
                                   {"journal": "Nature"})
        self.assertEqual(result["volume"], "unknown")
        self.assertEqual(result["journal"], "matched")


if __name__ == "__main__":
    unittest.main()
