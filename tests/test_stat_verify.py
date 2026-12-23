"""Offline numerical and extraction regressions."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"veridex"))
from stat_verify import checks, _tail


@pytest.mark.parametrize("report, expected", [
    ("t(28) = −2.20, p < .05", "supported"),
    ("t(28) = 0.01, p < .001", "contradicted"),
    ("t(28) = 2.0, p < .05", "supported"),  # rounded statistic can cross threshold
    ("Z = 1.960, p = .025", "insufficient"),  # possible one-tailed result
    ("z = 1.960, p = .050", "supported"),
    ("z = 2.58, p = .9", "contradicted"),
    ("F(1,23)=4.50, p < .05", "supported"),
    ("F(1)=4.50, p < .05", "insufficient"),
    ("χ²(2) = 5.991, p=.050", "supported"),
    ("chi-square(2) = 5.991, p=.90", "contradicted"),
    ("Bonferroni adjusted t(28)=2.20, p=.99", "insufficient"),
    ("t(0)=2.20, p=.04", "insufficient"),
    ("p-value = 1.1", "contradicted"),
    ("significant at α=.05 (p=.12)", "contradicted"),
    ("not statistically significant at alpha=.05 (p=.12)", "supported"),
    ("no significant difference at α=.05 (p<.05)", "contradicted"),
    ("statistically significant (p=.12)", "insufficient"),
    ("significant at α=.05 (p=.05)", "insufficient"),
    ("1 of 3 patients (33.3%)", "supported"),
    ("1/3 (35%)", "contradicted"),
    ("weighted 1/3 (35%)", "insufficient"),
    ("1 out of 0 (0%)", "insufficient"),
])
def test_reports(report, expected):
    rows = checks(report)
    assert len(rows) == 1
    assert rows[0]["quote"] in report and rows[0]["verdict"] == expected


@pytest.mark.parametrize("text", ["P=2 bar", "z=2.55, p=1e-2", "F(2.5, 3.5)=8, p=.05",
                                  "1,234/2000 (61.7%)", "p=2 × 10^-3"])
def test_unsupported_grammar(text):
    assert not checks(text)


def test_distributions_against_scipy():
    """Optional independent reference check. The deployed module only uses stdlib."""
    stats = pytest.importorskip("scipy.stats")
    from random import Random
    rng = Random(1327)
    for test in ("t", "f", "chi", "z"):
        for _ in range(1000):
            a, b = rng.randint(1, 500), rng.randint(1, 500)
            x = 10**rng.uniform(-1, 1) if test != "chi" else a*rng.uniform(.2, 2)
            reference = {"t": lambda: stats.t.sf(x, a)*2,
                         "f": lambda: stats.f.sf(x, a, b),
                         "chi": lambda: stats.chi2.sf(x, a),
                         "z": lambda: stats.norm.sf(x)*2}[test]()
            assert abs(reference-_tail(test, x, a, b)) < 1e-10
