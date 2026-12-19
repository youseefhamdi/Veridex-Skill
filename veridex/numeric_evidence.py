"""Conservative local bindings for reported rates. Never infer a missing operand."""
from decimal import Decimal
import re

INT = r"(?:\d{1,3}(?:,\d{3}){1,3}|\d{1,12})"
RATE = r"(?P<rate>\d{1,8}(?:\.\d{1,10})?)\s*%"
COUNT = rf"(?P<a>{INT})(?:\s+edits?)?\s*(?:/|\bof\s+)\s*(?P<b>{INT})"
LABEL = r"(?:\s+[A-Za-z][\w-]*){0,4}"
REVERSE = re.compile(rf"(?<![\w.,+−<>~-]){RATE}\s*\(\s*{COUNT}{LABEL}\s*\)", re.I)
FORWARD = re.compile(rf"(?<![\w.,/−+-]){COUNT}{LABEL}\s*\(\s*{RATE}\s*\)", re.I)
ROW = re.compile(rf"^\s*{COUNT}{LABEL}(?:\s+\(AUC\s*=\s*[\d.]+\))?[;,:]?\s*\n\s*{RATE}\s*$", re.I)
CAUTION = re.compile(r"\b(?:adjusted|weighted|standardized|median|mean|approximately|about|pooled across|confidence|CI|bound|relative|change|reduction|increase|uncertainty)\b|[≈~<>≤≥]", re.I)
EDIT = re.compile(r"\b(?:WER|CER|word error rate|character error rate)\b(?:\s+(?:was|is|of|=))?\s*$", re.I)


def pdf_layout(data, lines):
    """Bind only verbatim lines, in stream order. Never guess offsets after layout conversion."""
    import pymupdf
    layout = {}
    pos = offset = 0
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        for page in doc:
            for block in page.get_text("dict", flags=pymupdf.TEXTFLAGS_TEXT)["blocks"]:
                for line in block.get("lines", []):
                    text = "".join(span["text"] for span in line["spans"])
                    for part in text.splitlines():
                        if not part.strip():
                            continue
                        while pos < len(lines) and not lines[pos].strip():
                            pos += 1
                        if pos == len(lines) or not lines[pos].startswith(part, offset):
                            return {}
                        partial = bool(offset)
                        offset += len(part)
                        if offset < len(lines[pos]):
                            continue
                        offset = 0
                        pos += 1
                        if partial:
                            continue
                        layout[pos] = (page.number + 1, block["number"], list(line["bbox"]))
    return layout if not any(t.strip() for t in lines[pos:]) else {}


def aligned(layout, ids, row):
    if layout is None or len(ids) == 1:
        return True
    if any(i not in layout for i in ids):
        return False
    page, block, first = layout[ids[0]]
    for i in ids[1:]:
        p, b, last = layout[i]
        if (p, b) != (page, block):
            return False
        h = max(first[3]-first[1], last[3]-last[1])
        # Wrapped prose must overlap horizontally. A detached rate in a plot
        # must occupy the same compact row to the right of the count.
        if abs(last[1]-first[1]) > 1.65*h:
            return False
        if last[0] > first[2]:
            if not row or last[1] > first[1] + .5*h:
                return False
        elif last[2] < first[0] or last[1] < first[1] - .5*h:
            return False
        first = last
    return True


def verify(a, b, rate, edit=False, uncertain=False):
    a, b = (int(x.replace(",", "")) for x in (a, b))
    value = Decimal(rate)
    radius = Decimal(5).scaleb(value.as_tuple().exponent - 1)
    result = dict(numerator=a, denominator=b, reported=rate+"%",
                  metric="edit rate" if edit else "share")
    if uncertain or not b or (not edit and a > b):
        return dict(result, verdict="insufficient", reason="Check scope, denominator and weighting.")
    expected = Decimal(a)*100/b
    ok = abs(value*b - 100*a) <= radius*b
    return dict(result, verdict="supported" if ok else "contradicted",
                reason=f"{a}/{b} × 100 = {expected:.10g}% (rounding ±{radius} pp).")


def scan(lines, layout=None):
    for start, text in enumerate(lines):
        if "%" not in text and "/" not in text and " of " not in text:
            continue
        window = "\n".join(lines[start:start+3])
        matches = [(m, False) for m in REVERSE.finditer(window)
                   if m.start() < len(text) and "\n\n" not in m[0]]
        matches.extend((m, False) for m in FORWARD.finditer(window)
                       if m.start() < len(text) and "\n\n" not in m[0]
                       and ("\n" in m[0] or "," in m[0] or "edit" in m[0].lower()))
        row = ROW.fullmatch("\n".join(lines[start:start+2]))
        if row:
            matches.append((row, True))
        for m, is_row in matches:
            ids = list(range(start+1, start+2+m[0].count("\n")))
            prefix = re.split(r"[.;:]\s+", text[:m.start()])[-1]
            context = prefix + m[0]
            edit = bool(EDIT.search(prefix))
            uncertain = bool(CAUTION.search(context)) or not aligned(layout, ids, is_row)
            if is_row and layout and not uncertain:
                # Detached plot cells need a label above the count in its block.
                left, right = (layout[j][2] for j in ids)
                if right[0] > left[2]:
                    uncertain = (start not in layout or layout[start][:2] != layout[start+1][:2]
                                 or abs(layout[start][2][0]-left[0]) > 5
                                 or not re.search(r"[A-Za-z]{3}", lines[start-1]))
            if is_row and start and lines[start-1].strip() and "%" not in lines[start-1]:
                uncertain |= bool(CAUTION.search(lines[start-1]))
            result = verify(m["a"], m["b"], m["rate"], edit, uncertain)
            yield dict(result, kind="rate", line=start+1, lines=ids, quote=m[0],
                       binding="stacked" if is_row else "parenthesized")


def locate(row, layout):
    for key, prefix in (("line", ""), ("other_line", "other_"), ("header_line", "header_"), ("other_header_line", "other_header_")):
        if row.get(key) in layout:
            page, block, box = layout[row[key]]
            row[prefix+"page"] = page
            row[prefix+"block"] = block
            row[prefix+"bbox"] = box
    if row.get("lines") and all(i in layout for i in row["lines"]):
        row["boxes"] = [layout[i][2] for i in row["lines"]]
    return row


def table_rate(columns, cells, heading, line, text):
    """Require one unambiguous mapping, never select the nearest numeric cell."""
    labels = [c.lower().strip() for c in columns]
    groups = ({"events", "successes", "responders", "numerator"},
              {"total", "denominator", "n"}, {"rate", "rate (%)", "percentage", "percent"})
    indices = [[j for j, label in enumerate(labels) if label in group] for group in groups]
    if not all(len(x) == 1 for x in indices):
        return
    a, b, rate = (cells[x[0]] for x in indices)
    if not (re.fullmatch(INT, a) and re.fullmatch(INT, b) and re.fullmatch(RATE, rate)):
        return
    yield dict(verify(a, b, rate.rstrip("%").strip(), uncertain=bool(CAUTION.search(text))),
               kind="rate", line=line, lines=[heading, line], header_line=heading,
               quote=text, binding="labelled table")


def coverage(rows, lines, layout):
    counts = {v: sum(r["verdict"] == v for r in rows)
              for v in ("supported", "contradicted", "insufficient")}
    percent_lines = {i for i, t in enumerate(lines, 1) if re.search(r"\d\s*%", t)}
    linked = {i for r in rows if r["kind"] in ("share", "rate") and r["verdict"] != "insufficient"
              for i in r.get("lines", [r["line"]])}
    return dict(counts, percentage_lines=len(percent_lines),
                lines_with_checked_rate=len(percent_lines & linked),
                remaining_percentage_lines=sorted(percent_lines - linked),
                layout="text" if layout is None else "mapped" if layout else "unmapped")


INTERVAL = re.compile(r"\s*\[\s*(\d{1,3}(?:\.\d{1,6})?)%?\s*,\s*(\d{1,3}(?:\.\d{1,6})?)%?\s*\]\s*")
WILSON = re.compile(r"(?i)\b95%\s+Wilson\s+CI\s*$")


def wilson(row, lines, layout):
    """Only the explicitly labelled two-sided 95% score interval in a plotted row."""
    from statistics import NormalDist
    if not layout or row["binding"] != "stacked" or row["verdict"] == "insufficient":
        return
    a, n = row["numerator"], row["denominator"]
    first, rate = row["lines"]
    end = rate + 1
    if end not in layout or not aligned(layout, [rate, end], False):
        return
    interval = INTERVAL.fullmatch(lines[end-1])
    if not interval:
        return
    page, _, box = layout[first]
    right = layout[rate][2]
    if right[0] < box[2] or abs(layout[end][2][0]-right[0]) > 4:
        return
    for header in range(first-1, max(0, first-40), -1):
        if header not in layout or layout[header][0] != page:
            break
        title = lines[header-1]
        if re.search(r"\b(?:CI|confidence|interval|caption|figure|table)\b", title, re.I):
            hx, hy = layout[header][2][:2]
            if (not WILSON.search(title) or re.search(r"adjust|one.sided|correct|weighted", title, re.I)
                    or not box[0] <= hx <= right[0] or abs(hy-box[1]) > 180):
                break
            for z in (NormalDist().inv_cdf(.975), 1.96):
                p = a/n
                center = (p + z*z/(2*n))/(1+z*z/n)
                half = z*(p*(1-p)/n + z*z/(4*n*n))**.5/(1+z*z/n)
                bounds = [max(0, center-half)*100, min(1, center+half)*100]
                ok = all(abs(float(v)-target) <= .5*10**-len(v.partition(".")[2])+1e-10
                         for v,target in zip(interval.groups(), bounds))
                if ok:
                    break
            yield dict(kind="wilson", line=end, lines=[header,first,rate,end],
                       header_line=header, quote=lines[end-1], numerator=a, denominator=n,
                       verdict="supported" if ok else "contradicted",
                       reason=f"95% Wilson score interval (z={z:.8g}) for {a}/{n}: [{bounds[0]:.6g}, {bounds[1]:.6g}]%.")
            break
