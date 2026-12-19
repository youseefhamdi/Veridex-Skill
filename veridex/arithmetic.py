"""Conservative arithmetic checks on reviewer-authored prose. Never evaluate arbitrary input."""
from decimal import Decimal, ROUND_HALF_UP
import re
from prose_math import relations

N = r"[-+]?(?:\d+(?:\.\d+)?|\.\d+)"
UNIT = r"(?:ns|[µμu]s|ms|s|seconds?|minutes?|min|hours?|h)"
SCALE = {"ns": "1e-9", "μs": "1e-6", "µs": "1e-6", "us": "1e-6", "ms": ".001",
         "min": "60", "minute": "60", "minutes": "60", "h": "3600", "hour": "3600", "hours": "3600"}
RESULT = rf"\s*(?:=|≈|equals?|yields?|gives?|is|implies|results? in)\s*(?:a\s+)?(?:about\s+|approximately\s+)?(?P<r>{N})(?!\d|\.\d)(?P<percent>\s*(?:%|percent\b))?"
EXPRESSION = re.compile(
    rf"(?<![\w.])(?P<a>{N})\s*(?P<u>{UNIT})?\s*(?P<op>divided by|minus|plus|times|[÷/*×+−-])"
    rf"\s*(?P<b>{N})\s*(?P<v>{UNIT})?{RESULT}", re.I)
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


def problems(text, ratios=()):
    for line in re.split(r"(?<=[.!?])\s+|[;\n]", text or ""):
        line = re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))", "", line)
        from constraints import conflicts, equations, partial
        yield from conflicts(line)
        spans = []
        for equation, ok in equations(line):
            spans.append(equation.span())
            if not ok:
                yield f"invalid comparison {equation.group()}"
        for kind, a, b, raw, value, phrase in relations(line):
            if kind=="share" and not 0 <= a <= b:
                yield "count outside population"
            if value is None:
                yield f"{kind} needs a valid nonzero denominator"
            elif not matches(value, raw):
                yield f"{phrase} conflicts with {value.normalize():f} ({kind})"
        for m in EXPRESSION.finditer(line):
            if partial(line,m.start()) or any(start <= m.start() < end for start,end in spans):
                continue
            a, u, op, b, v, raw, percent = m.groups()
            op = op.lower()
            a, b = Decimal(a), Decimal(b)
            if op in ("/", "÷", "divided by"):
                if not b:
                    yield "division by zero"
                    continue
                result = timing(a,u)/timing(b,v)
                if percent:
                    result *= 100
            elif op in ("*", "×", "times"):
                result = a*b
            elif u == v:
                result = a+b if op in ("plus","+") else a-b
            else:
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
    fields.extend((name,item.text,item.related_claims) for name,item in points)
    for field,text,keys in fields:
        ratios = set()
        for key in keys:
            row = rows.get(key,{})
            if key in timing_claims and row.get("operation") == "ratio":
                a,b = map(Decimal,row["values"])
                if b:
                    ratios.add(a/b)
        for problem in problems(text,ratios):
            detail = "" if log.audit.get("confidential") else f": {problem}"
            yield f"Arithmetic mismatch in {field}{detail}. Recheck operands, units and rounding."
