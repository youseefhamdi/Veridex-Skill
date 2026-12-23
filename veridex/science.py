"""Source-linked arithmetic, restricted algebra and non-executing artifact checks."""
import ast
import csv
from collections import Counter
from decimal import Decimal, DecimalException
from fractions import Fraction
from hashlib import sha256
from io import StringIO
import json
from math import comb
from pathlib import Path
import re


def text(record, key):
    value = record.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Supply nonempty {key}")
    return value.strip()


def number(value):
    if isinstance(value, bool):
        raise ValueError("Expected finite decimal")
    try:
        text = str(value).replace("−", "-")
        if "," in text:
            text = re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))", "", text)
        n = Decimal(text)
    except DecimalException as exc:
        raise ValueError("Expected finite decimal") from exc
    if not n.is_finite() or abs(n.as_tuple().exponent) > 100 or len(n.as_tuple().digits) > 50:
        raise ValueError("Expected finite decimal of reasonable precision")
    return n


def compare(result, record):
    tolerance = number(record.get("tolerance"))
    if tolerance < 0:
        raise ValueError("Nonnegative absolute tolerance required")
    expected = number(record.get("expected"))
    return abs(result - expected) <= tolerance, f"computed {result}, expected {expected} ± {tolerance}"


def numeric_tokens(source):
    # A full numeric token is required, so 8 cannot match 80 or 0.8.
    source = re.sub(r"(?<=\d),(?=\d{3}\b)", "", source)
    pattern = r"(?<![\w.])[-+−]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?(?!\w|\.\d)"
    return [number(t) for t in re.findall(pattern, source)]


def scoped_values(rec, values):
    contexts = rec["contexts"]
    if (not isinstance(contexts, list) or len(contexts) != 2
            or not all(isinstance(c, dict) for c in contexts)):
        raise ValueError("Provide two operand contexts")
    factors = {"s": 0, "ms": -3, "us": -6, "µs": -6, "μs": -6, "ns": -9}
    unit = text(rec, "unit")
    unmatched, converted = set(), []
    for c, value in zip(contexts, values):
        for field in ("row", "column"):
            text(c, field)
        for field in ("metric", "cohort", "split", "run"):
            if text(c, field) != text(rec, field):
                unmatched.add(field)
        for field in ("baseline", "denominator", "interval", "selection"):
            if field in rec or any(field in context for context in contexts):
                if text(c,field) != text(rec,field):
                    unmatched.add(field)
        original = text(c, "unit")
        if unit != original:
            if original not in factors or unit not in factors:
                raise ValueError("Incompatible or unknown unit conversion")
            parts = value.as_tuple()
            value = Decimal((parts.sign, parts.digits, parts.exponent + factors[original] - factors[unit]))
        converted.append(value)
    return converted, sorted(unmatched)


def comparison(rec):
    vals = rec.get("values")
    if not isinstance(vals, list) or len(vals) != 2:
        raise ValueError("Supply exactly two values")
    a, b = map(number, vals)
    if "operands" in rec:
        for anchor, value in zip(rec["operands"], (a, b)):
            if value not in numeric_tokens(anchor["quote"]):
                raise ValueError("Missing operand in its own cited location")
        source = ""
    else:
        source = rec["quote"]
        tokens = numeric_tokens(source)
        for value in (a, b):
            if value not in tokens:
                raise ValueError("Missing numeric operand in cited quote")
            tokens.remove(value)
    op = rec.get("operation")
    if op not in ("ratio", "difference", "percent") or (op != "difference" and b == 0):
        raise ValueError("Unknown operation or zero denominator")
    if op in ("difference", "percent"):
        normalized = re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))", "", source)
        range_pattern = re.compile(
            r"\bfrom\s+([-+−]?\d+(?:\.\d+)?)(?:\s*(?:%|[A-Za-zµμ°]+))?\s+to\s+"
            r"([-+−]?\d+(?:\.\d+)?)(?:\s*(?:%|[A-Za-zµμ°]+))?(?!\d|\.\d)", re.I)
        ranges = range_pattern.findall(normalized)
        if len(ranges) > 1:
            raise ValueError("Supply one comparison range; multiple ranges are ambiguous")
        if len(ranges) == 1 and (b, a) != tuple(map(number, ranges[0])):
            raise ValueError("Check comparison order. Supply final then initial value.")
    if "contexts" in rec:
        (a, b), _ = scoped_values(rec, (a, b))
    result = a - b if op == "difference" else a / b if op == "ratio" else (a-b)*100/b
    ok, detail = compare(result, rec)
    return ("consistent" if ok else "conflict"), f"{op}({a}, {b}) {detail}"


def add(a, b, sign=1):
    result = dict(a)
    for k, value in b.items():
        result[k] = result.get(k, 0) + sign * value
    return {k: v for k, v in result.items() if v}


def mul(a, b):
    result = {}
    for i, x in a.items():
        for j, y in b.items():
            result[i+j] = result.get(i+j, 0) + x*y
    return {k: v for k, v in result.items() if v}


def rational(expr, divisors):
    """Construct numerator and denominator polynomials. Preserve every original divisor."""
    if not isinstance(expr, str) or len(expr) > 200 or not re.fullmatch(r"[x0-9()+*/ \-]+", expr):
        raise ValueError("Use x, integers, parentheses and + - * / only")
    try:
        tree = ast.parse(expr.strip(), mode="eval")
    except SyntaxError as exc:
        raise ValueError("Invalid expression") from exc
    if sum(1 for _ in ast.walk(tree)) > 80:
        raise ValueError("Expression too complex")

    def visit(node):
        one = {0: 1}
        if isinstance(node, ast.Name) and node.id == "x":
            return {1: 1}, one
        if isinstance(node, ast.Constant) and type(node.value) is int:
            return ({0: node.value} if node.value else {}), one
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            a, b = visit(node.operand)
            return mul({0: -1}, a), b
        if isinstance(node, ast.BinOp):
            a, b = visit(node.left)
            c, d = visit(node.right)
            if isinstance(node.op, ast.Div):
                divisors.append(c)
                return mul(a, d), mul(b, c)
            if isinstance(node.op, ast.Mult):
                return mul(a, c), mul(b, d)
            if isinstance(node.op, (ast.Add, ast.Sub)):
                sign = -1 if isinstance(node.op, ast.Sub) else 1
                return add(mul(a, d), mul(c, b), sign), mul(b, d)
        raise ValueError("Unsupported expression")
    return visit(tree.body)


def identity(lhs, rhs, domain):
    if domain not in ("real", "positive", "nonnegative", "nonzero"):
        raise ValueError("Unsupported domain")
    divisors = []
    a, b = rational(lhs, divisors)
    c, d = rational(rhs, divisors)
    for poly in divisors:
        if not poly:
            return "conflict", "identically zero divisor"
        if max(poly) > 1:
            return "unresolved", "nonlinear divisor requires an independent domain check"
        if 1 in poly:
            root = Fraction(-poly.get(0, 0), poly[1])
            if (domain == "real" or root > 0 or (domain == "nonnegative" and root == 0)
                    or (domain == "nonzero" and root != 0)):
                return "conflict", f"undefined at x={root}"
    diff = add(mul(a, d), mul(c, b), -1)
    if not diff:
        return "consistent", "exact identity on the declared domain"
    # A nonzero degree-d polynomial cannot vanish at d+1 distinct positive integers.
    witness = next(x for x in range(1, max(diff)+2) if sum(v*x**k for k, v in diff.items()))
    return "conflict", f"counterexample x={witness}"


def paired(rec, folder, files, private_root=None):
    def read(key):
        path = folder / text(rec, key)
        if private_root is not None:
            from session_policy import check_file
            check_file(private_root, path)
        path = path.resolve()
        if not path.is_file() or path.stat().st_size > 16 * 1024**2:
            raise ValueError(f"Missing or oversized {key}")
        raw = path.read_bytes()
        files[key] = dict(path=str(path), sha256=sha256(raw).hexdigest())
        return raw.decode("utf-8-sig")

    if not re.fullmatch(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}", text(rec, "commit")):
        raise ValueError("Record the complete source commit")
    config = json.loads(read("config"))
    if not isinstance(config, dict) or not config:
        raise ValueError("Supply a nonempty JSON configuration")
    for key in ("metric", "unit", "split", "cohort", "run"):
        if key in config and config[key] != rec[key]:
            raise ValueError(f"Configuration mismatch for {key}")
    partitions = json.loads(read("partitions"))
    if not isinstance(partitions, dict) or not {"train", "test", rec["split"]} <= set(partitions):
        raise ValueError("Supply train, test and evaluated partition IDs")
    seen = set()
    overlap = set()
    for ids in partitions.values():
        if not isinstance(ids, list) or not ids or not all(isinstance(i, str) and i.strip() for i in ids):
            raise ValueError("Each partition needs a list of nonempty unit IDs")
        ids = [i.strip() for i in ids]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate unit within partition")
        overlap.update(seen.intersection(ids))
        seen.update(ids)
    reader = csv.DictReader(StringIO(read("results")))
    required = {"seed", "baseline", "proposed"}
    allowed = required | {"baseline_status", "proposed_status", "status"}
    if not reader.fieldnames or not required <= set(reader.fieldnames) or set(reader.fieldnames) - allowed:
        raise ValueError("Expected CSV columns seed,baseline,proposed")
    policy = rec.get("completion_policy", "complete_pairs")
    if policy not in ("complete_pairs", "pairwise_complete"):
        raise ValueError("Unsupported completion_policy")
    ok_labels = {"", "ok", "complete", "completed", "success", "done"}
    def explicit_status(value):
        if value is None:
            return None
        text = value.strip().casefold()
        return None if text in ok_labels else (text or "missing")
    def cell(value):
        if value is None or not value.strip():
            return None, "missing"
        try:
            return number(value), None
        except ValueError:
            return None, value.strip().casefold()
    deltas = {}
    baseline_done = proposed_done = total = 0
    incomplete = {"baseline": Counter(), "proposed": Counter()}
    for row in reader:
        seed = (row["seed"] or "").strip()
        if not seed or seed in deltas or None in row:
            raise ValueError("Missing or duplicate paired seed, or extra columns")
        total += 1
        baseline, bstat = cell(row["baseline"])
        proposed, pstat = cell(row["proposed"])
        if "baseline_status" in row and row["baseline_status"] is not None:
            es = explicit_status(row["baseline_status"])
            if es:
                bstat, baseline = es, None
        if "proposed_status" in row and row["proposed_status"] is not None:
            es = explicit_status(row["proposed_status"])
            if es:
                pstat, proposed = es, None
        if "status" in row and row["status"] is not None:
            es = explicit_status(row["status"])
            if es:
                if baseline is None and proposed is None:
                    bstat = bstat or es
                    pstat = pstat or es
                elif proposed is None or baseline is not None:
                    pstat, proposed = es, None
                else:
                    bstat, baseline = es, None
        if baseline is None:
            incomplete["baseline"][bstat or "missing"] += 1
        else:
            baseline_done += 1
        if proposed is None:
            incomplete["proposed"][pstat or "missing"] += 1
        else:
            proposed_done += 1
        if baseline is not None and proposed is not None:
            deltas[seed] = proposed - baseline
        if len(deltas) > 1000:
            raise ValueError("At most 1000 paired seeds")
    if len(deltas) < 2:
        raise ValueError("At least two complete pairs required")
    ok, summary = compare(sum(deltas.values()) / len(deltas), rec)
    pos = sum(v > 0 for v in deltas.values())
    neg = sum(v < 0 for v in deltas.values())
    n = pos + neg
    completion = (f"mean paired change {summary}, wins by sign +{pos}/-{neg}, ties {len(deltas)-n}, "
                  f"completed baseline {baseline_done}/{total}, proposed {proposed_done}/{total}, "
                  f"complete pairs {len(deltas)}/{total}")
    reasons = []
    for arm in ("baseline", "proposed"):
        if incomplete[arm]:
            reasons.append(arm + " " + ", ".join(f"{k}={v}" for k, v in sorted(incomplete[arm].items())))
    if reasons:
        completion += "; incomplete: " + "; ".join(reasons)
    summary = completion
    if overlap:
        return "conflict", f"partition overlap ({len(overlap)} IDs), {summary}"
    if not n:
        return ("unresolved" if ok else "conflict"), summary + ", all ties, no sign test"
    tail = sum(comb(n, i) for i in range(min(pos, neg)+1))
    p = min(Decimal(1), Decimal(2*tail) / (2**n))
    reported, tolerance = number(rec.get("reported_p")), number(rec.get("p_tolerance"))
    if not 0 <= reported <= 1 or not 0 <= tolerance <= 1:
        raise ValueError("Probability and p_tolerance must be in [0, 1]")
    ok = ok and abs(p - reported) <= tolerance
    return ("consistent" if ok else "conflict"), summary + f", two-sided sign p={p}, reported {reported} ± {tolerance}"


def record(path, lines, quoted_span, *, private_root=None):
    rec = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(rec, dict):
        raise ValueError("Supply a JSON check object")
    name, kind = text(rec, "id"), text(rec, "kind")
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", name):
        raise ValueError("Use a short check ID")
    def anchor(row):
        if not isinstance(row, dict) or type(row.get("line")) is not int:
            raise ValueError("Supply a manuscript line and quote")
        return quoted_span(lines, row["line"], text(row, "quote"))

    if "operands" in rec:
        operands = rec["operands"]
        if (kind != "comparison" or not isinstance(operands, list) or len(operands) != 2
                or "line" in rec or "quote" in rec):
            raise ValueError("Provide two operand anchors instead of a shared quote")
        anchors = [anchor(row) for row in operands]
        if anchors[0] == anchors[1]:
            raise ValueError("Use distinct operand locations or one shared quote")
        evidence = dict(operands=anchors)
    else:
        evidence = anchor(rec)
    files = {}
    if kind == "identity":
        lhs, rhs, domain = (text(rec, k) for k in ("lhs", "rhs", "domain"))
        equation = re.sub(r"\s", "", lhs + "=" + rhs)
        pattern = r"(?<![0-9x.+*/-])" + re.escape(equation) + r"(?![0-9x+*/-]|\.\d)"
        if not re.search(pattern, re.sub(r"\s", "", evidence["quote"])):
            raise ValueError("Cite the exact equation before checking it")
        status, detail = identity(lhs, rhs, domain)
        detail = f"{lhs} = {rhs} ({domain}): {detail}"
    elif kind == "stratified":
        from stat_verify import stratified_counts
        for field in ("metric","inference_unit","assumptions"):
            text(rec,field)
        results=stratified_counts(rec.get("groups"),lines,quoted_span)
        status="consistent"
        detail=(f"{rec['metric']} · observation-weighted {results['observation_weighted']}, "
                f"equal-group {results['group_weighted']}, group range {results['minimum']} to {results['maximum']}. "
                "Descriptive sensitivity only. Check group overlap, selection and independence.")
    elif kind == "inference":
        status, detail = inference(rec,evidence["quote"])
        if status!="unresolved" and inference(rec,lines[evidence["line"]-1])[0]!=status:
            status, detail = "unresolved", "Inspect the complete source line and test specification"
    elif kind in ("comparison", "paired"):
        context = " / ".join(text(rec, k) for k in ("metric", "unit", "split", "cohort", "run"))
        status, detail = comparison(rec) if kind == "comparison" else paired(rec, path.parent, files, private_root)
        detail = f"{context}: {detail}"
    else:
        raise ValueError("Unknown scientific check")
    row = dict(kind=kind, status=status, finding=detail, evidence=evidence, inputs=rec, files=files)
    if kind=="stratified":
        row["sensitivity"]=results
    if kind=="paired":
        from stat_verify import replication_scope
        row["replication"]=replication_scope(rec)
        if row["replication"]=="different units":
            row.update(arithmetic=status, status="unresolved" if status=="consistent" else status,
                       finding=detail+" · replication unit differs from inference target")
    if kind == "comparison":
        row.update(arithmetic=status, comparability="unchecked")
        if "contexts" in rec:
            _, mismatch = scoped_values(rec, map(number, rec["values"]))
            row["comparability"] = "mismatch" if mismatch else "matched"
            if mismatch:
                row["status"] = "conflict"
                row["finding"] += " · mismatched " + ", ".join(mismatch)
    return name, row


def issues(claim, rows, *, private_root=None):
    for name, row in rows.items():
        if row["status"] != "consistent" and claim.status == "supported":
            yield f"Reconcile {claim.id}/{name} ({row['status']}) or revise the claim verdict"
        for key, info in row["files"].items():
            path = Path(info["path"])
            try:
                if private_root is not None:
                    from session_policy import check_file
                    check_file(private_root, path)
                valid = path.is_file() and path.stat().st_size <= 16 * 1024**2 and sha256(path.read_bytes()).hexdigest() == info["sha256"]
            except (ValueError, OSError):
                valid = False
            if not valid:
                yield f"{claim.id}/{name} {key} changed or missing. Repeat the check."


def normal_pairs(quote):
    token = r"([+-]?(?:\d+(?:\.\d+)?|\.\d+))"
    return re.finditer(r"\bz\s*=\s*"+token+r"\s*[,;]\s*p\s*=\s*"+token+r"(?!\w|\.\d)",quote,re.I)


def inference(rec, quote):
    """One explicitly matched, unadjusted two-sided standard normal test."""
    from math import erfc, sqrt
    if rec.get("model") != "two-sided-normal" or rec.get("adjusted") is not False:
        return "unresolved", "Requires one unadjusted two-sided standard normal test"
    matches = [m.groups() for m in normal_pairs(quote)]
    if len(matches)!=1 or re.search(r"one[- ](?:tailed|sided)|\badjusted\b|corrected",quote,re.I):
        return "unresolved", "Need one explicit z = value, p = value pair and matching assumptions"
    z,p = map(number,matches[0])
    if not 0 <= p <= 1:
        return "conflict", "Probability outside [0,1]"
    if max(abs(z),abs(p))>100 or min(z.as_tuple().exponent,p.as_tuple().exponent)<-12:
        return "unresolved", "Outside numerical resolution"
    dz,dp = (10.**x.as_tuple().exponent/2 for x in (z,p))
    lo,hi = erfc((abs(float(z))+dz)/sqrt(2)), erfc(max(0,abs(float(z))-dz)/sqrt(2))
    left,right = max(0,float(p)-dp),min(1,float(p)+dp)
    detail = f"Two-sided normal p in [{lo:.10g}, {hi:.10g}], reported interval [{left:.10g}, {right:.10g}]"
    if hi+1e-14 < left or right+1e-14 < lo:
        return "conflict", detail
    if left <= .05 <= right or lo <= .05 <= hi or p in (0,1):
        return "unresolved", detail + " (boundary or rounding)"
    return "consistent", detail
