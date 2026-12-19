"""Bounded optional local tools. No shell, document paths or text as executable input."""
import re
import subprocess
from pathlib import Path
from constraints import equations


def execute(command, records):
    if not records:
        return []
    out = subprocess.run(command, input="\n".join(records)+"\n", text=True, capture_output=True,
                         timeout=90,check=False)
    if out.returncode or len(out.stdout.splitlines())!=len(records):
        raise ValueError("Local numerical backend failed or returned incomplete output")
    return out.stdout.splitlines()


def rust_ranks(exe, lines, queries):
    if not queries or not exe:
        return {}
    rows = list(dict.fromkeys(queries))
    clean = [" ".join(s.splitlines()) for s in [*lines,*rows]]
    proc = subprocess.run([str(exe.resolve())],input="\n".join([str(len(lines)),*clean])+"\n",
                          text=True,capture_output=True,timeout=90,check=False)
    ranks = proc.stdout.splitlines()
    if proc.returncode or len(ranks)!=len(rows):
        raise ValueError("Invalid Rust retrieval response")
    result = {q:list(map(int,r.split())) for q,r in zip(rows,ranks)}
    if any(i<1 or i>len(lines) for v in result.values() for i in v):
        raise ValueError("Invalid line in Rust retrieval response")
    return result


BOUND = re.compile(r"([A-Za-z][A-Za-z0-9_]{0,30})\s*(<=|>=|=|<|>|≤|≥)\s*(-?\d{1,15}(?:\.\d{1,12})?)")


def exact_interval(x,n):
    """Central Clopper-Pearson limits using the local regularized beta function."""
    from stat_verify import _beta
    if not 0 <= x <= n or not 0 < n <= 1_000_000:
        raise ValueError("Reference interval outside supported count range")
    def quantile(a,b,p):
        left,right=0.,1.
        for _ in range(60):
            mid=(left+right)/2
            if _beta(a,b,mid)<p:
                left=mid
            else:
                right=mid
        return (left+right)/2
    return [quantile(x,n-x+1,.025) if x else 0.,
            quantile(x+1,n-x,.975) if x<n else 1.]


def scientific_checks(lines, audits, bounds=None, exact=None):
    checks, rows, requests = [], [], []
    for i,text in enumerate(lines,1):
        # Only complete standalone assertions, never fragments of surrounding prose.
        if len(text)>500 or not re.search(r"[=<>≤≥]",text):
            continue
        for match, ok in equations(text):
            if match[0].strip()==text.strip().rstrip(".") and "≈" not in text:
                checks.append(dict(line=i,quote=text,kind="literal expression",consistent=ok))
        if not bounds:
            continue
        parts = re.split(r"\s+(?:and|AND)\s+|\s*∧\s*",text.strip().rstrip("."))
        found = [BOUND.fullmatch(t) for t in parts]
        if 2<=len(found)<=32 and all(found) and len({m[1] for m in found})==1:
            rows.append(dict(line=i,quote=text,kind="simultaneous real bounds"))
            requests.append(" ".join(m[2].replace("≤","<=").replace("≥",">=")+" "+m[3] for m in found))
    if requests:
        for row,answer in zip(rows,execute([str(bounds.resolve())],requests)):
            if answer not in ("sat","unsat","unknown"):
                raise ValueError("Invalid Z3 result")
            checks.append(dict(row,status=answer))
    valid = [r for r in audits if r["kind"]=="rate" and r["metric"]=="share"
             and r["verdict"]=="supported"]
    if exact:
        requests = [f'{r["numerator"]} {r["denominator"]}' for r in valid]
        answers = execute(["Rscript","--vanilla",str(exact.resolve())],requests)
    for i,r in enumerate(valid):
        record = dict(lines=r["lines"],kind="conditional 95% binomial interval",
                      assumptions="independent Bernoulli trials")
        try:
            low,high = exact_interval(r["numerator"],r["denominator"])
        except (ValueError,ArithmeticError):
            checks.append(dict(record,status="outside numerical limits"))
            continue
        if exact:
            pair = list(map(float,answers[i].split()))
            if len(pair)!=2 or not all(abs(a-b)<1e-7 for a,b in zip(pair,(low,high))):
                raise ValueError("Disagreement between R and local binomial limits")
            record["cross_checked"]="R binom.test"
        checks.append(dict(record,bounds=[low,high]))
    return checks


def inspect_pdf(data, ocr=False):
    import pymupdf
    results = []
    with pymupdf.open(stream=data,filetype="pdf") as doc:
        for page in doc:
            entry = dict(page=page.number+1,tables=[],figures=[],captions=[])
            # Prefer actual ruling lines over inferred whitespace columns.
            import inspect
            params = inspect.signature(pymupdf.table.find_tables).parameters
            ruled = page.find_tables(use_layout=False).tables if "use_layout" in params else []
            for t in ruled or page.find_tables().tables:
                entry["tables"].append(dict(method="ruled" if ruled else "detected",bbox=list(t.bbox),rows=t.extract(),
                    cells=[[list(c) if c else None for c in row.cells] for row in t.rows]))
            for item in page.get_image_info():
                entry["figures"].append(dict(bbox=list(item["bbox"]),kind="raster"))
            for block in page.get_text("blocks"):
                if re.match(r"^\s*(?:fig(?:ure)?\.?|table)\s+(?:\d+|[IVX]+)\b",block[4],re.I):
                    entry["captions"].append(dict(bbox=list(block[:4]),quote=block[4]))
            for rect in page.cluster_drawings():
                if rect.width>55 and rect.height>40:
                    entry["figures"].append(dict(bbox=list(rect),kind="vector"))
            if ocr and (entry["figures"] or not page.get_text().strip()):
                scale = min(2.5,2400/max(page.rect.width,page.rect.height,1))
                pix = page.get_pixmap(matrix=pymupdf.Matrix(scale,scale),colorspace=pymupdf.csGRAY)
                proc = subprocess.run(["tesseract","stdin","stdout","--psm","11"],input=pix.tobytes("png"),
                                      capture_output=True,timeout=45,check=False)
                if proc.returncode:
                    raise ValueError("Local OCR failed")
                entry["unverified_ocr"] = proc.stdout.decode("utf-8",errors="replace")
            results.append(entry)
    return results
