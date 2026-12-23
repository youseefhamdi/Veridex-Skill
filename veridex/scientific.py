"""Bounded optional local tools. No shell, document paths or text as executable input."""
import re
import subprocess
from pathlib import Path
from constraints import equations
from research_checks import caption_label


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


def numeric_rows(words):
    """Keep physical row candidates separate from inferred cells and reading order."""
    groups=[]
    for word in sorted(words,key=lambda w:(w[1]+w[3],w[0])):
        mid=(word[1]+word[3])/2
        if not groups or mid-groups[-1][0]>min(2.5,(word[3]-word[1])/3):
            groups.append((mid,[]))
        groups[-1][1].append(word)
    rows=[]
    for _,group in groups:
        group.sort(key=lambda w:w[0])
        if sum(bool(re.fullmatch(r"[+−-]?\d[\d,.]*%?",w[4])) for w in group)<2:
            continue
        # A wide gap is a hint, never proof of a column boundary.
        if not any(b[0]-a[2]>max(6,a[3]-a[1]) for a,b in zip(group,group[1:])):
            continue
        rows.append(dict(bbox=[min(w[0] for w in group),min(w[1] for w in group),
                               max(w[2] for w in group),max(w[3] for w in group)],
                         words=[dict(text=w[4],bbox=list(w[:4])) for w in group]))
    return rows


def inspect_pdf(data, ocr=False, native=None, axes=None, cuda=None):
    if ocr:
        raise ValueError("Use an authorized cloud host with image input for OCR")
    import base64
    from types import SimpleNamespace
    from pdf_guard import parse
    results = parse(data, "axes" if axes else "science")
    for entry in results:
        for table in entry["tables"]:
            table["spans"] = cell_spans(table["cells"], native)
        for figure in entry["figures"]:
            if "_gray" in figure:
                width, height, encoded = figure.pop("_gray")
                samples = base64.b64decode(encoded, validate=True)
                if not (0 < width <= 1602 and 0 < height <= 1602 and len(samples) == width * height):
                    raise ValueError("Invalid grayscale projection")
                pix = SimpleNamespace(width=width, height=height, samples=samples)
                figure["axis_candidates"] = axis_candidates(pix, axes, cuda)
    return results


def crop_layout(data, page):
    """Return PDF-space page prose/graphics layout for crop QA in the worker."""
    from pdf_guard import parse
    info = parse(data, "crop_layout", int(page))
    if not isinstance(info, dict) or not info.get("width") or not info.get("height"):
        raise ValueError("Invalid page layout")
    prose = info.get("prose_rects", [])
    width = float(info["width"])
    left = [r for r in prose if (r[0] + r[2]) / 2.0 < width / 2.0]
    right = [r for r in prose if (r[0] + r[2]) / 2.0 >= width / 2.0]
    band_width = width / 2.0 if left and right else width
    return dict(width=width, height=float(info["height"]), prose_rects=prose,
                band_width=band_width, had_graphics=bool(info.get("had_graphics")))


def _inspect_pages(doc, axes):
    """Worker only. Native executables remain outside the parser sandbox."""
    import base64
    import pymupdf
    results = []
    for page in doc:
        entry = dict(page=page.number+1,tables=[],figures=[],captions=[])
        entry["numeric_row_candidates"]=numeric_rows(page.get_text("words"))
        # Prefer actual ruling lines over inferred whitespace columns.
        import inspect
        params = inspect.signature(pymupdf.table.find_tables).parameters
        ruled = (page.find_tables(use_layout=False) if "use_layout" in params else page.find_tables()).tables
        for t in ruled:
            entry["tables"].append(dict(method="ruled" if ruled else "detected",bbox=list(t.bbox),rows=t.extract(),
                cells=[[list(c) if c else None for c in row.cells] for row in t.rows]))
            table = entry["tables"][-1]
            table["percentage_check"] = percentage_check(table["rows"],page.get_textbox(t.bbox))
        for item in page.get_image_info():
            entry["figures"].append(dict(bbox=list(item["bbox"]),kind="raster"))
        for block in page.get_text("blocks"):
            first_line = str(block[4]).strip().splitlines()[0] if str(block[4]).strip() else ""
            label = caption_label(first_line)
            if label:
                entry["captions"].append(dict(bbox=list(block[:4]),quote=block[4],label=label))
        for rect in page.cluster_drawings():
            if rect.width>55 and rect.height>40:
                entry["figures"].append(dict(bbox=list(rect),kind="vector"))
        if axes:
            for figure in entry["figures"]:
                rect = pymupdf.Rect(figure["bbox"]) & page.rect
                if rect.is_empty:
                    continue
                scale = min(2.,1600/max(rect.width,rect.height,1))
                pix = page.get_pixmap(matrix=pymupdf.Matrix(scale,scale),clip=rect,colorspace=pymupdf.csGRAY)
                if pix.width and pix.height:
                    figure["_gray"] = [pix.width, pix.height, base64.b64encode(pix.samples).decode()]
        results.append(entry)
    return results


def cell_spans(cells, native=None):
    """Map each physical cell to half-open column and row intervals."""
    boxes = [tuple(round(v,1) for v in box) for row in cells for box in row if box]
    if not boxes:
        return []
    x = sorted({v for box in boxes for v in box[::2]})
    y = sorted({v for box in boxes for v in box[1::2]})
    if len(x)<2 or len(y)<2:
        return []
    if native:
        fields = [len(x),len(y),*x,*y,*(v for box in boxes for v in box)]
        answer, = execute([str(native.resolve())],["G "+" ".join(map(str,fields))])
        values = list(map(int,answer.split()))
        if len(values)!=4*len(boxes):
            raise ValueError("Incomplete grid")
        spans = [values[i:i+4] for i in range(0,len(values),4)]
    else:
        xs,ys = ({v:i for i,v in enumerate(axis)} for axis in (x,y))
        spans = [[xs[a],ys[b],xs[c],ys[d]] for a,b,c,d in boxes]
    result = []
    for box,(a,b,c,d) in zip(boxes,spans):
        if not (0<=a<=c<len(x) and 0<=b<=d<len(y)) or (x[a],y[b],x[c],y[d])!=box:
            raise ValueError("Invalid grid boundaries")
        if a<c and b<d:
            result.append(dict(bbox=box,columns=[a,c],rows=[b,d]))
    return result


def axis_candidates(pix,device,cuda=None):
    """Return dense horizontal/vertical ink runs as hints in crop pixels."""
    w,h = pix.width,pix.height
    if device=="cuda":
        if not cuda:
            raise ValueError("Supply a trusted --cuda-axes executable")
        proc = subprocess.run([str(cuda.resolve())],input=f"{w} {h}\n".encode()+pix.samples,
                              capture_output=True,timeout=45,check=False)
        if proc.returncode:
            raise ValueError("CUDA axis projection failed")
        sums = list(map(int,proc.stdout.split()))
        if len(sums)!=w+h or any(not 0<=n<=(h if i<w else w) for i,n in enumerate(sums)):
            raise ValueError("Invalid CUDA projection")
        columns,rows = sums[:w],sums[w:]
    else:
        import numpy as np
        ink = np.frombuffer(pix.samples,dtype=np.uint8).reshape(h,w)<128
        columns,rows = ink.sum(axis=0),ink.sum(axis=1)
    result = dict(width=w,height=h,device=device)
    for key,counts,size in (("vertical",columns,h),("horizontal",rows,w)):
        indices = [i for i,n in enumerate(counts) if 100*n>=55*size]
        runs = []
        for i in indices:
            if runs and runs[-1][1]==i:
                runs[-1][1]+=1
            else:
                runs.append([i,i+1])
        result[key] = runs
    return result


def percentage_check(rows,source):
    """Flag discordant readings without guessing which decimal placement is valid."""
    from collections import Counter
    from decimal import Decimal
    def values(text):
        matches = re.findall(r"(?<![\d.])([+−-]?\d+(?:[ \t]*\.[ \t]*\d+)?)[ \t]*%",text)
        return Counter(Decimal(re.sub(r"\s","",x.replace("−","-"))) for x in matches)
    grid = values("\n".join(cell for row in rows for cell in row if cell))
    page = values(source)
    return dict(status="inspect original" if grid!=page else ("same values" if grid else "no percentages"),
                grid_only=[str(x) for x in (grid-page).elements()],
                source_only=[str(x) for x in (page-grid).elements()])
