"""Local consistency of explicit test reports and unweighted count percentages.

No raw-data inference. A contradiction identifies an inconsistent tuple, never
which operand was wrong. All quotes are direct slices of the original string.
"""
from math import erfc, exp, lgamma, log, log1p, sqrt
import re

_NUMBER = r"[+−-]?(?:[0-9]{1,12}(?:\.[0-9]{1,12})?|\.[0-9]{1,12})"
_END = r"(?![\w%]|[.,][0-9]|\s*[×*]\s*10)"
_P = rf"\bp\s*(?P<op><=|>=|=|<|>|≤|≥)\s*(?P<p>{_NUMBER}){_END}"
_TEST = re.compile(
    rf"\b(?:(?P<test>t|f|χ²|χ2|chi[- ]square(?:d)?|chi2)\s*\(\s*"
    rf"(?P<a>[0-9]{{1,7}})(?:\s*,\s*(?P<b>[0-9]{{1,7}}))?\s*\)|(?P<z>z))"
    rf"\s*=\s*(?P<x>{_NUMBER})\s*(?:[,;:]\s*\(?|\()\s*{_P}", re.I)
_COUNT = r"(?:[0-9]{1,3}(?:,[0-9]{3}){1,3}|[0-9]{1,12})"
_SHARE = re.compile(
    rf"(?<![\w.,/−+-])({_COUNT})(?:\s*/\s*|\s+(?:out\s+)?of\s+)({_COUNT})"
    rf"(?:\s+(?:patients|participants|cases|subjects|samples|trials|respondents))?"
    rf"\s*\(\s*({_NUMBER})\s*%\s*\)", re.I)
_SIGNIFICANCE = re.compile(
    rf"\b(?P<neg>not\s+(?:a\s+)?|no\s+|non[- ]?)?(?:statistically\s+)?significant\b"
    rf"(?:\s+(?:difference|effect|result))?(?:\s+at\s+(?:α|alpha)\s*=\s*(?P<alpha>{_NUMBER}))?"
    rf"\s*[(,:]\s*{_P}", re.I)
_ADJUSTED = re.compile(r"\b(?:adjusted|weighted|standardized|corrected|bonferroni|holm|fdr|permutation|bootstrap|"
                       r"one[- ](?:tailed|sided)|directional|multiple comparisons)\b", re.I)
_SCOPE_SEP = re.compile(r"[;:!?,\n]|\.(?=\s|$)|\b(?:and|but|while|whereas|although|yet)\b", re.I)
_POST_SEP = re.compile(r"[;:!?\n]|\.(?=\s|$)|\b(?:and|but|while|whereas|although|yet)\b", re.I)
_ADJUST_VERB = re.compile(r"\b(?:is|are|was|were|be|been|being|has|have|had|do|does|did|"
                          r"gave|gives?|show(?:s|ed|n)?|report(?:s|ed|ing)?|find(?:s|ing)?|found|"
                          r"observe[sd]?|measure[sd]?|record(?:s|ed|ing)?|yield(?:s|ed|ing)?|"
                          r"produc(?:e[sd]?|ing)|contain(?:s|ed|ing)?|includ(?:e[sd]?|ing)|"
                          r"us(?:e[sd]?|ing)|evaluat(?:e[sd]?|ing)|analyz(?:e[sd]?|ing)|"
                          r"analys(?:e[sd]?|ing)|appl(?:y|ies|ied|ying))\b", re.I)
_OUTCOME = re.compile(r"\b(?:rate|rates|proportion|percentage|share|test|tests|statistic|"
                      r"estimate|value|score|accuracy|precision|recall|outcome|result|"
                      r"t-test|p-value|interval)\b", re.I)


def _scope_adjusted(text, match):
    """Restrict adjustment/weighting cues to the calculation's own clause."""
    prefix = text[:match.start()]
    separators = list(_SCOPE_SEP.finditer(prefix))
    pre = prefix[separators[-1].end():] if separators else prefix
    suffix = text[match.end():]
    post_sep = _POST_SEP.search(suffix)
    post = suffix[:post_sep.start()] if post_sep else suffix
    for cue in _ADJUSTED.finditer(pre):
        between = pre[cue.end():]
        if _ADJUST_VERB.search(between) and not _OUTCOME.search(between):
            continue
        return True
    return bool(_ADJUSTED.search(post))


def _beta(a, b, x):
    """Regularized incomplete beta, via the continued fraction (DLMF §8.17)."""
    if x <= 0 or x >= 1:
        return float(x >= 1)
    if x > (a + 1) / (a + b + 2) + 1e-15:
        return 1 - _beta(b, a, 1 - x)
    factor = exp(lgamma(a+b) - lgamma(a) - lgamma(b) + a*log(x) + b*log1p(-x))
    c = 1.0
    d = h = 1 / (1 - (a+b)*x / (a+1))
    for m in range(1, 501):
        n = a + 2*m
        for k in (m*(b-m)*x / ((n-1)*n), -(a+m)*(a+b+m)*x / (n*(n+1))):
            d = 1 / (1 + k*d)
            c = 1 + k/c
            h *= c*d
        if abs(c*d - 1) < 1e-14:
            return factor*h/a
    raise ArithmeticError("incomplete beta did not converge")


def _chi(df, value):
    """Upper gamma tail by recurrence for positive integer degrees of freedom."""
    x = value / 2
    if x == 0:
        return 1.0
    a = .5 if df % 2 else 1.
    total = erfc(sqrt(x)) if df % 2 else exp(-x)
    while a < df/2:
        total += exp(a*log(x) - x - lgamma(a+1))
        a += 1
    return min(total, 1.0)


def _tail(test, x, a, b):
    if test == "z":
        return erfc(x/sqrt(2))
    if test == "t":
        return _beta(a/2, .5, a/(a+x*x))
    if test == "f":
        return _beta(b/2, a/2, b/(b+a*x))
    return _chi(a, x)


def _number(raw):
    return float(raw.replace("−", "-"))


def _radius(raw):
    return .5 * 10 ** -len(raw.partition(".")[2])


def _reported(m):
    p = _number(m["p"])
    if not 0 <= p <= 1:
        return None
    if m["op"] == "=":
        r = _radius(m["p"])
        return max(0, p-r), min(1, p+r)
    if m["op"] in ("<", "≤", "<="):
        return 0, p
    return p, 1


def _test_result(m, text):
    test = (m["test"] or "z").lower()
    a, b = int(m["a"] or 1), int(m["b"] or 1)
    x = _number(m["x"])
    if (test == "f") != bool(m["b"]) or not 1 <= min(a, b) <= max(a, b) <= 10000:
        return "insufficient", "Missing or unsupported degrees of freedom."
    if test not in ("t", "z") and x < 0:
        return "contradicted", "A conventional F or chi-square statistic cannot be negative."
    if _scope_adjusted(text, m):
        return "insufficient", "Tail choice or adjustment may change the reference distribution."
    r = _radius(m["x"])
    try:
        low = _tail(test, abs(x)+r, a, b)
        high = _tail(test, max(0, abs(x)-r), a, b)
    except (ArithmeticError, ValueError):
        return "insufficient", "Reference distribution could not be evaluated reliably."
    p, q = _reported(m)
    # Allow numerical error and either rounding endpoint.
    def overlaps(lo, hi):
        return lo <= q+1e-10 and hi >= p-1e-10
    reason = f"Allowing statistic rounding, conventional p is in [{low:.8g}, {high:.8g}]."
    if overlaps(low, high):
        return "supported", reason
    if test in ("t", "z") and (overlaps(low/2, high/2) or overlaps(1-high/2, 1-low/2)):
        return "insufficient", "One-sided testing could explain the reported p."
    return "contradicted", reason


def _decision(m, text):
    if not m["alpha"] or _scope_adjusted(text, m):
        return "insufficient", "Check the prespecified alpha and any multiplicity adjustment."
    alpha = _number(m["alpha"])
    p, q = _reported(m)
    if not 0 < alpha < 1 or not (q < alpha or p > alpha or
                                 q == alpha and m["op"] == "<" or
                                 p == alpha and m["op"] == ">"):
        return "insufficient", "The threshold or rounded p does not resolve significance."
    consistent = (q <= alpha) != bool(m["neg"])
    return ("supported" if consistent else "contradicted"), f"Compare reported p with alpha={alpha:g}."


def _sentence(text, match):
    boundaries = r"(?<=[.!?])\s+|[;\n]"
    before = re.split(boundaries, text[:match.start()])[-1]
    after = re.split(boundaries, text[match.end():], maxsplit=1)[0]
    return before + match.group() + after



_EQUIVALENCE_CONCLUSION = re.compile(
    r"\b(?:equivalent|equivalence|no (?:true |real )?(?:difference|effect)|"
    r"absence of (?:a )?(?:difference|effect))\b", re.I)
_NONSIGNIFICANCE = re.compile(
    r"\b(?:no (?:statistically )?significant (?:difference|effect|association|result)|"
    r"not (?:statistically )?significant|failed to (?:reach|show) significance|"
    r"p\s*(?:>|≥|>=|=)\s*0?\.\d+)\b", re.I)
_EQUIVALENCE_TEST = re.compile(
    r"\b(?:TOST|two[- ]one[- ]sided|equivalence (?:margin|test|bound|interval)|"
    r"non[- ]inferiority|margin\s*(?:of|=|±)|±)\b", re.I)
_OBSERVED_POWER = re.compile(
    r"\b(?:post[- ]?hoc|observed|achieved|retrospective)\s+power\b"
    r"(?:\s*(?:=|was|is|of|:))?\s*(?:0?\.\d+|\d+(?:\.\d+)?%?)", re.I)


def _interpretive_sentences(text):
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+|\n+", text or "") if part.strip()]


def claims(text):
    """Flag equivalence and observed-power inferences that are not established."""
    rows = []
    if not isinstance(text, str):
        return rows
    for sentence in _interpretive_sentences(text):
        if (not _EQUIVALENCE_TEST.search(sentence)
                and _EQUIVALENCE_CONCLUSION.search(sentence)
                and _NONSIGNIFICANCE.search(sentence)
                and not re.search(r"\bnot\s+(?:equivalent|equivalence)\b", sentence, re.I)):
            rows.append(dict(
                kind="equivalence", quote=sentence, verdict="insufficient",
                reason="Nonsignificance alone is not equivalence; state an equivalence margin and test.",
            ))
        if _OBSERVED_POWER.search(sentence):
            rows.append(dict(
                kind="power", quote=sentence, verdict="insufficient",
                reason="Observed/post-hoc power is computed from the observed effect and does not establish sensitivity; report a priori power or an interval.",
            ))
    return rows

def checks(text):
    """Return explicit consistency checks, with ambiguous reports left unresolved."""
    rows = []
    for kind, pattern, verify in (("test", _TEST, _test_result),
                                  ("significance", _SIGNIFICANCE, _decision)):
        for m in pattern.finditer(text):
            if _reported(m) is None:
                verdict, reason = "contradicted", "A p-value must be between zero and one."
            else:
                verdict, reason = verify(m, text)
            rows.append(dict(kind=kind, quote=m.group(), verdict=verdict, reason=reason))
    # Bare p can denote a physical quantity or model parameter.
    for m in re.finditer(_P.replace(r"\bp", r"\bp[- ]value"), text, re.I):
        if _reported(m) is None:
            rows.append(dict(kind="probability", quote=m.group(), verdict="contradicted",
                             reason="A p-value must be between zero and one."))
    for m in _SHARE.finditer(text):
        a, b = int(m[1].replace(",", "")), int(m[2].replace(",", ""))
        if not b or _scope_adjusted(text, m):
            verdict, reason = "insufficient", "Verify the denominator or weighting."
        else:
            expected = a*100/b
            ok = a <= b and abs(_number(m[3])-expected) <= _radius(m[3])+1e-12
            verdict = "supported" if ok else "contradicted"
            reason = f"The unweighted count implies {expected:.10g}%."
        rows.append(dict(kind="share", quote=m.group(), verdict=verdict, reason=reason))
    rows.extend(claims(text))
    return rows


def interval_relation(claim, source):
    """Check membership only for exactly aligned interval descriptions."""
    prefix = r"(.{0,160}(?:confidence interval|\bci)\b.{0,120}?)"
    m = re.fullmatch(prefix+rf" (?:was|is|=) [\[(]({_NUMBER})\s*,\s*({_NUMBER})[\])]", source)
    if not m:
        return
    q = re.fullmatch(re.escape(m[1])+rf" (includes|contains|excludes|does not include) ({_NUMBER})", claim)
    if not q:
        return
    lo, hi, value = _number(m[2]), _number(m[3]), _number(q[2])
    if lo >= hi or value in (lo,hi):
        return "insufficient","Check ordering and rounding at the interval boundary."
    inside = lo < value < hi
    agrees = inside == (q[1] in ("includes","contains"))
    return ("supported" if agrees else "contradicted"), f"Compare {value:g} to [{lo:g}, {hi:g}]."


def replication_scope(inputs):
    """These are reviewer declarations. Distinct labels alone never establish independence."""
    measured = inputs.get("measured_unit")
    target = inputs.get("inference_unit")
    if not measured and not target:
        return "unverified"
    if not all(isinstance(value,str) and value.strip() for value in (measured,target)):
        raise ValueError("Supply both measured_unit and inference_unit")
    def canonical(value):
        from unit_notation import canonical_unit
        return canonical_unit(" ".join(value.split()))
    return "different units" if canonical(measured)!=canonical(target) else "same declared unit"


def stratified_counts(groups, lines, quoted_span):
    """Compare two estimands without assuming independent observations."""
    from fractions import Fraction
    if not isinstance(groups, list) or len(groups)<2:
        raise ValueError("Supply at least two named groups")
    rates, used = {}, set()
    total=successes=0
    for row in groups:
        if not isinstance(row,dict):
            raise ValueError("Expected named counts")
        name,x,n,line,quote=(row.get(k) for k in ("name","x","n","line","quote"))
        if (not isinstance(name,str) or not name.strip() or name.strip().casefold() in rates
            or any(type(v)!=int for v in (x,n,line)) or not 0<=x<=n or n<=0
            or not isinstance(quote,str) or name not in quote
            or not re.search(rf"(?<![.\d]){x}\s*/\s*{n}(?!\d|\.\d)",quote)
            or (line,quote) in used):
            raise ValueError("Bind each distinct group to its reported numerator and denominator")
        quoted_span(lines,line,quote)
        used.add((line,quote))
        rates[name.strip().casefold()]=Fraction(x,n)
        successes+=x
        total+=n
    pooled=Fraction(successes,total)
    mean=sum(rates.values())/len(rates)
    return dict(observation_weighted=str(pooled),group_weighted=str(mean),
                minimum=str(min(rates.values())),maximum=str(max(rates.values())),
                difference=str(pooled-mean),groups=len(rates))
