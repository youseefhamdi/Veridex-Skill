import unittest

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "veridex"))

from heading_rules import bibliography_heading, normalize_tex


class BibliographyHeadingTests(unittest.TestCase):
    def test_plain_titles_case_and_whitespace(self):
        for heading in (
            "References",
            "REFERENCES",
            "references",
            "Literature Cited",
            "literature cited",
            "Bibliography",
            "Works Cited",
            "  Works   Cited  ",
        ):
            with self.subTest(heading=heading):
                self.assertTrue(bibliography_heading(heading))

    def test_numbered_hierarchical_and_roman_headings(self):
        for heading in (
            "1 References",
            "1. References",
            "1.1 References",
            "1.1. References",
            "2.3.4 Bibliography",
            "IV. References",
            "IV References",
            "iv) Works Cited",
            "(3) Literature Cited",
            "(IV) References",
            "10: Bibliography",
        ):
            with self.subTest(heading=heading):
                self.assertTrue(bibliography_heading(heading))

    def test_markdown_headings(self):
        for heading in (
            "# References",
            "## 2. Literature Cited",
            "### 2.1.1 Bibliography",
            "#### IV. Works Cited",
            "##### References #####",
            "  ## 3 References  ",
        ):
            with self.subTest(heading=heading):
                self.assertTrue(bibliography_heading(heading))

    def test_latex_section_and_subsection_headings(self):
        for heading in (
            r"\section{References}",
            r"\section*{References}",
            r"\subsection{Literature Cited}",
            r"\subsection*{Works Cited}",
            r"\section{2.1 Bibliography}",
            r"\subsection[Refs]{References}",
            r"\section*{References}\label{sec:refs}",
            r"\subsection{Literature Cited} \label{sec:lit}",
            r"\subsection{  Works   Cited  }",
        ):
            with self.subTest(heading=heading):
                self.assertTrue(bibliography_heading(heading))

    def test_rejects_normal_prose_and_partial_lines(self):
        for line in (
            "",
            "   ",
            "References are listed at the end.",
            "See References for details.",
            "The bibliography covers many topics.",
            "Works Cited by many authors",
            "Literature Cited in this section",
            "1. References are listed below.",
            "References [1] and [2]",
            "References.",
            "# References are important",
            "## References and Notes",
            r"\section{References} are listed below.",
            r"\section{References",
            "1References",
            "Section 1 References",
            "A. References",
            "#References",
            "####### References",
        ):
            with self.subTest(line=line):
                self.assertFalse(bibliography_heading(line))

    def test_non_string_is_not_a_heading(self):
        self.assertFalse(bibliography_heading(None))


class NormalizeTexTests(unittest.TestCase):
    def test_section_and_subsection_to_markdown(self):
        self.assertEqual(normalize_tex(r"\section{Introduction}"), "# Introduction")
        self.assertEqual(normalize_tex(r"\section*{Introduction}"), "# Introduction")
        self.assertEqual(normalize_tex(r"\subsection{Related Work}"), "## Related Work")
        self.assertEqual(normalize_tex(r"\subsection*{Related Work}"), "## Related Work")
        self.assertEqual(
            normalize_tex(r"\section[Intro]{Introduction}"), "# Introduction"
        )
        self.assertEqual(normalize_tex(r"  \subsection{ Methods }  "), "## Methods")

    def test_trailing_labels_are_not_part_of_the_heading(self):
        self.assertEqual(
            normalize_tex(r"\section{References}\label{sec:refs}"), "# References"
        )
        self.assertEqual(
            normalize_tex(r"\subsection*{Works Cited} \label{refs}"),
            "## Works Cited",
        )

    def test_escaped_percentages(self):
        self.assertEqual(normalize_tex(r"Accuracy was 95\%."), "Accuracy was 95%.")
        self.assertEqual(normalize_tex(r"\section{95\% Coverage}"), "# 95% Coverage")
        self.assertEqual(normalize_tex(r"100\% and 50\%"), "100% and 50%")

    def test_percent_escaping_respects_backslash_pairs(self):
        self.assertEqual(normalize_tex(r"a \\% b"), r"a \\% b")
        self.assertEqual(normalize_tex(r"a \\\% b"), r"a \\% b")

    def test_other_text_and_tex_are_left_untouched(self):
        self.assertEqual(
            normalize_tex(r"\section{References} trailing"),
            r"\section{References} trailing",
        )
        self.assertEqual(
            normalize_tex(r"\subsubsection{Details}"), r"\subsubsection{Details}"
        )
        self.assertEqual(normalize_tex(r"\input{chapter1}"), r"\input{chapter1}")
        self.assertEqual(normalize_tex("Plain text"), "Plain text")
        self.assertEqual(
            normalize_tex(r"\section{References} % comment"),
            r"\section{References} % comment",
        )


if __name__ == "__main__":
    unittest.main()
