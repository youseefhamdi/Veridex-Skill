"""Conservative arithmetic checks on reviewer-authored prose. Never evaluate arbitrary input."""
from decimal import Decimal, ROUND_HALF_UP
import re
from prose_math import relations
from unit_checks import UNIT as SYMBOL, binary, compact_units, PERCENT

N = r"[-+]?(?:\d+(?:\.\d+)?|\.\d+)"
UNIT = r"(?:ns|[µμu]s|ms|s|seconds?|minutes?|min|hours?|h)"
SCALE = {"ns": "1e-9", "μs": "1e-6", "µs": "1e-6", "us": "1e-6", "ms": ".001",
         "min": "60", "minute": "60", "minutes": "60", "h": "3600", "hour": "3600", "hours": "3600"}
RESULT = rf"\s*(?:=|≈|equals?|yields?|gives?|is|implies|results? in)\s*(?:a\s+)?(?:about\s+|approximately\s+)?(?P<r>{N})(?!\d|\.\d)(?P<percent>\s*{PERCENT})?"
EXPRESSION = re.compile(
    rf"(?<![\w.])(?P<open>(?:\(\s*)*)(?P<a>{N})\s*(?P<u>{SYMBOL})?\s*(?P<op>divided by|minus|plus|times|[÷/*×+−-])"
    rf"\s*(?P<b>{N})\s*(?P<v>{SYMBOL})?(?P<close>(?:\s*\))*){RESULT}(?:\s*(?P<out>{SYMBOL}))?", re.I)
SPEED = re.compile(rf"(?<![\w.])({N})\s*[x×]\s*speed[ -]?up\b|\bspeed[ -]?up(?: of| is|:)?\s*({N})\s*[x×]", re.I)
TIMING = re.compile(rf"\bbaseline\s*[:=]?\s*({N})\s*({UNIT})\b.{{0,48}}?\bproposed\s*[:=]?\s*({N})\s*({UNIT})\b",re.I)
CHANGE = re.compile(rf"\bfrom\s+({N})\s*%?\s+to\s+({N})\s*%?\s*,?\s*(?:a(?:n)?\s+)?({N})\s*(percentage points?|percent|%)\s*(decrease|increase|drop|reduction|gain|rise)\b",re.I)


LEADING_CHANGE = re.compile(
    rf"\b(increased|rose|grew|decreased|declined|fell|dropped|reduced)\s+by\s+({N})\s*"
    rf"(percentage points?|percent|%)\s*[,]?\s*from\s+({N})\s*%?\s+to\s+({N})(?!\d|\.\d)", re.I)


def changes(line):
    yield from CHANGE.findall(line)
    for verb, raw, unit, a, b in LEADING_CHANGE.findall(line):
        direction = "increase" if verb.lower() in ("increased","rose","grew") else "decrease"
        yield a, b, raw, unit, direction


def matches(expected, raw):
    value = Decimal(raw)
    # Permit rounding to the displayed decimal places. Integer claims are exact.
    if value == expected:
        return True
    if "." not in raw or expected.adjusted() - value.as_tuple().exponent >= 27:
        return False
    return expected.quantize(value, rounding=ROUND_HALF_UP) == value


def timing(value, unit):
    return Decimal(value) * Decimal(SCALE.get((unit or "").lower(), "1"))


DISPUTE = re.compile(
    rf"The paper incorrectly claims (({N} [+-] {N}) = ({N}))\. The correct (sum|difference) is ({N})\."
)


def verified_disputes(text, quotes):
    """Replace only a quoted, false equation with its independently checked correction."""
    from constraints import literal
    def replace(m):
        equation, expr, wrong, kind, right = m.groups()
        operator = " + " if kind == "sum" else " - "
        if operator in expr and any(re.search(r"(?<![\w.])"+re.escape(equation)+r"(?!\w|\.\d)",q) for q in quotes):
            try:
                value = literal(expr)
            except (ValueError,SyntaxError):
                return m.group()
            if value == Decimal(right) and value != Decimal(wrong):
                return expr+" = "+right+"."
        return m.group()
    return DISPUTE.sub(replace,text or "")


def problems(text, ratios=(), quotes=()):
    text = compact_units(verified_disputes(text,quotes))
    for line in re.split(r"(?<=[.!?])\s+|[;\n]", text or ""):
        line = re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))", "", line)
        from percent_math import invalid_percent_sums
        for equation in invalid_percent_sums(line):
            yield f"invalid percentage equation {equation}"
        from unit_area import area_verdict
        area = area_verdict(line.strip().removesuffix("."))
        if area is not None:
            if not area:
                yield f"invalid area equation {line}"
            continue
        from constraints import conflicts, equations, partial
        yield from conflicts(line)
        spans = []
        invalid = set()
        for equation, ok in equations(line):
            spans.append(equation.span())
            if not ok:
                invalid.add(equation.start())
                yield f"invalid comparison {equation.group()}"
        for kind, a, b, raw, value, phrase in relations(line):
            if kind=="share" and not 0 <= a <= b:
                yield "count outside population"
            if value is None:
                yield f"{kind} needs a valid nonzero denominator"
            elif not matches(value, raw):
                yield f"{phrase} conflicts with {value.normalize():f} ({kind})"
        for m in EXPRESSION.finditer(line):
            if m.start() in invalid or partial(line,m.start()) or (not (m["out"] or m["percent"]) and any(start <= m.start() < end for start,end in spans)):
                continue
            raw = m["r"]
            try:
                result = binary(m)
            except ValueError as error:
                yield str(error)
                continue
            if not matches(result,raw):
                yield f"{m.group()} conflicts with {result.normalize():f}"
        for a,b,raw,unit,direction in changes(line):
            a,b = Decimal(a),Decimal(b)
            delta = b-a if direction.lower() in ("increase","gain","rise") else a-b
            if not unit.lower().startswith("percentage point"):
                if a <= 0:
                    yield "relative change needs a positive baseline"
                    continue
                delta = delta*100/a
            if not matches(delta,raw):
                yield f"reported change {raw} {unit} conflicts with {delta.normalize():f}"
        match = TIMING.search(line)
        expected = set(ratios)
        if match:
            a,u,b,v = match.groups()
            if not Decimal(b):
                yield "speedup has a zero denominator"
                continue
            expected = {timing(a,u)/timing(b,v)}
        for speed in SPEED.finditer(line):
            # Quoted or disputed manuscript claims are not reviewer endorsements.
            if re.search(r"\b(claimed|claims?|reported|disputed|alleged|incorrect|unsupported)\b",line[:speed.start()],re.I):
                continue
            if re.match(r"\s+(?:claim|is (?:wrong|incorrect|unsupported|overstated))",line[speed.end():],re.I):
                continue
            raw = speed[1] or speed[2]
            if expected and not any(matches(v,raw) for v in expected):
                yield f"{raw}× speedup conflicts with the checked ratio(s) {', '.join(sorted(str(v) for v in expected))}"


def issues(log, points):
    rows = log.audit["math"]
    timing_claims = {c.id for c in log.claims if re.search(
        r"speed[ -]?up|latency|timing|runtime|execution time|faster", c.text, re.I)}
    decision = log.audit.get("decision", {})
    fields = [("summary", log.review_outline.summary, rows)]
    fields.extend((field, decision.get(field), rows)
                  for field in ("reason", "revision", "acceptance", "alternative", "optional"))
    fields.extend((criterion, entry["finding"], rows)
                  for criterion, entry in log.audit.get("journal", {}).items())
    from audit import premises
    checks = log.audit.get("checks",{})
    for name,item in points:
        clauses = premises(item)
        for number,clause in enumerate(clauses,1):
            keys = [key for key in item.related_claims if len(clauses)==1 or
                    checks.get(f"{name}/{key}",{}).get("premise")==number]
            fields.append((name,clause,keys))
    for field,text,keys in fields:
        ratios = set()
        for key in keys:
            row = rows.get(key,{})
            if key in timing_claims and row.get("operation") == "ratio":
                a,b = map(Decimal,row["values"])
                if b:
                    ratios.add(a/b)
        quotes = [log.audit.get("checks",{}).get(f"{field}/{key}",{}).get("evidence",{}).get("quote","") for key in keys]
        for problem in problems(text,ratios,quotes):
            detail = "" if log.audit.get("confidential") else f": {problem}"
            yield f"Arithmetic mismatch in {field}{detail}. Recheck operands, units and rounding."
