"""Offline candidate generation. Nothing here is a scientific verdict."""
import re
from heading_rules import bibliography_heading, normalize_tex
from triage import role, calibration, appendix_heading
from precision import abstract_score, body_claim
from discourse_weights import THRESHOLD
from collections import defaultdict

SIGNAL = re.compile(
    r"\b(?:we (?:show|prove|introduce|present|propose|demonstrate|establish)|"
    r"for (?:every|all|any)|there exists?|theorem|lemma|corollary|implies|guarantees?|"
    r"(?:fig(?:ure)?|table|equation|eq)\.?\s*\d+[a-z]?|"
    r"first|novel|outperform\w*|surpass\w*|state.of.the.art|improv\w*|"
    r"reduc\w*|increase\w*|decrease\w*|achiev\w*|faster|speedup|fell|"
    r"accuracy|latency|costs?|efficiency|twice|replications?|independent|selection|robust\w*|significant\w*)\b|"
    r"∀|∃|\\(?:forall|exists|(?:auto|c|C)?ref)\b|\d\s*[%×]|首次|我们提出|提高|降低|准确率|显著|优于", re.I)
TOKEN = re.compile(r"\b[\w-]{3,}\b|\d+(?:\.\d+)?[%×x]?", re.I)
TEX = re.compile(r"\\(?:begin\{(?:figure|table)\*?\}|documentclass|label\{|(?:auto|eq|c|C)?ref\{|TODO\b)")
COMMAND = re.compile(r"\\(label|(?:auto|eq|c|C)?ref|begin|end)\s*\{([^{}]+)\}|"
                     r"\\(caption|captionof|TODO|todo)\b|\?\?|\bTBD\b")
LITERAL = re.compile(r"\\begin\{(verbatim\*?|lstlisting|minted)\}|\\end\{(verbatim\*?|lstlisting|minted)\}"
                     r"|\\verb\*?([^\w\s])(.*?)\3")
_VERB = re.compile(r"\\verb\*?([^\w\s])(.*?)\1")


def _strip_comment(line):
    for match in re.finditer("%", line):
        slashes = 0
        pos = match.start() - 1
        while pos >= 0 and line[pos] == "\\":
            slashes += 1
            pos -= 1
        if slashes % 2 == 0:
            return line[:match.start()]
    return line


def clean(lines):
    block = None
    for line in lines:
        if block:
            end = re.search(r"\\end\{" + re.escape(block) + r"\}", line)
            if end:
                block = None
            yield ""
            continue
        begin = re.search(r"\\begin\{(verbatim\*?|lstlisting|minted)\}", line)
        if begin:
            block = begin[1]
            yield line[:begin.start()]
            continue
        tex_line = bool(TEX.search(line)) or line.lstrip().startswith("%")
        line = _VERB.sub("", line)
        if tex_line:
            line = _strip_comment(line)
        yield line


FLOAT_ENVS = {"figure", "table", "listing", "algorithm", "wrapfigure", "wraptable"}
EQUATION_ENVS = {"equation", "align", "gather", "multline", "eqnarray"}
CITE_RE = re.compile(
    r"\\[A-Za-z]*cite[A-Za-z]*\*?(?:\s*\[[^\]]*\]){0,2}\s*\{([^{}]+)\}"
)
BIB_KEY_RE = re.compile(r"@([A-Za-z]+)\s*\{\s*([^,\s]+)\s*,")


def _is_tex(lines):
    return any(TEX.search(line) or re.search(r"\\(?:section|subsection|cite|label|ref|begin|end)\b", line)
               for line in lines)


def bib_report(lines, bib_text):
    """Check local citation keys against a local BibTeX string. No network."""
    if not isinstance(bib_text, str):
        raise ValueError("Supply bibliography text or omit it")
    entries = []
    for number, line in enumerate(bib_text.splitlines(), 1):
        for match in BIB_KEY_RE.finditer(line):
            entries.append((match[2], number))
    defined = defaultdict(list)
    for key, number in entries:
        defined[key].append(number)
    duplicates = {key: locs for key, locs in defined.items() if len(locs) > 1}
    citations = defaultdict(list)
    for number, line in enumerate(lines, 1):
        for match in CITE_RE.finditer(line):
            for key in match[1].split(","):
                key = key.strip()
                if key:
                    citations[key].append(number)
    missing = {key: lines_ for key, lines_ in citations.items() if key not in defined}
    uncited = sorted(set(defined) - set(citations))
    return dict(defined=set(defined), duplicates=duplicates, missing=missing, uncited=uncited)


def bib_warnings(lines, bib_text):
    report = bib_report(lines, bib_text)
    warnings = []
    for key, locs in sorted(report["duplicates"].items()):
        warnings.append(dict(line=locs[1], issue="duplicate bib key " + key))
    for key, locs in sorted(report["missing"].items()):
        warnings.append(dict(line=locs[0], issue="citation key missing from bib " + key))
    return warnings


def consistency_warnings(lines, term_groups=None):
    """Advisory legend/terminology checks. Never a scientific verdict."""
    warnings = []
    for number, line in enumerate(lines, 1):
        if re.search(r"\b(?:mean\s*[±+-]\s*SD|SD\b)", line, re.I) and re.search(r"\b(?:95\s*%\s*CI|confidence interval)\b", line, re.I):
            warnings.append(dict(line=number, issue="caption reports both SD and CI; verify which uncertainty is displayed"))
    if term_groups:
        joined = [(number, line) for number, line in enumerate(lines, 1)]
        for group in term_groups:
            if not isinstance(group, (list, tuple)) or len(group) < 2:
                continue
            variants = [str(v).strip() for v in group if isinstance(v, str) and v.strip()]
            found = {v: [n for n, line in joined if v in line] for v in variants}
            active = [v for v, locs in found.items() if locs]
            if len(active) > 1:
                for variant in active:
                    for number in found[variant]:
                        warnings.append(dict(line=number, issue="term variant in configured group: " + variant))
    return warnings


def lint(lines, *, bib_text=None, term_groups=None):
    labels, refs, floats, equations = defaultdict(list), defaultdict(list), [], []
    equation_labels = []
    warnings = []
    def warn(line, issue):
        warnings.append(dict(line=line, issue=issue))
    for i, line in enumerate(lines, 1):
        for m in COMMAND.finditer(line):
            cmd, value = m[1] or m[3], (m[2] or "").strip()
            if cmd in ("begin", "end"):
                env = value.rstrip("*")
                starred = value.endswith("*")
                if env in FLOAT_ENVS:
                    if cmd == "begin":
                        floats.append([i, False, False, env])
                    elif floats:
                        first, caption, label, _env = floats.pop()
                        if not caption:
                            warn(first, "missing caption")
                        if not label:
                            warn(first, "missing label")
                elif env in EQUATION_ENVS and not starred:
                    if cmd == "begin":
                        equations.append([i, False])
                    elif equations:
                        first, labelled = equations.pop()
                        if not labelled:
                            warn(first, "missing equation label")
            elif cmd in ("caption","captionof"):
                if floats:
                    floats[-1][1] = True
            elif cmd == "label":
                labels[value].append(i)
                if floats:
                    floats[-1][2] = True
                if equations:
                    equations[-1][1] = True
                    equation_labels.append((value, i))
            elif cmd and cmd.endswith("ref"):
                # Handle grouped references such as \cref{fig:a,tab:b}.
                for key in value.split(","):
                    refs[key.strip()].append(i)
            else:
                warn(i, "possible placeholder")
    for key, locations in labels.items():
        if len(locations) > 1:
            warn(locations[1], "duplicate label " + key)
        eq_label = any(name == key for name, _ in equation_labels)
        if (key.startswith(("fig:", "tab:", "eq:")) or eq_label) and key not in refs:
            warn(locations[0], "no reference found for " + key)
    for key, locations in refs.items():
        if key not in labels:
            warn(locations[0], "unresolved reference " + key)
    if bib_text is not None:
        warnings.extend(bib_warnings(lines, bib_text))
    warnings.extend(consistency_warnings(lines, term_groups))
    return warnings


def lint_info(lines, *, bib_text=None, term_groups=None):
    """Return explicit skipped status for non-TeX inputs plus any warnings."""
    if not _is_tex(lines):
        return dict(status="skipped", reason="no TeX source", warnings=[])
    return dict(status="checked", reason=None, warnings=lint(lines, bib_text=bib_text, term_groups=term_groups))


BOUNDARY = re.compile(
    r"(?<=[。！？；؟])|(?<!fig\.)(?<!eq\.)(?<=[.!?;])\s+|"
    r"\s+(?:and|but)\s+(?=(?:we |also |reduce|increase|improve|lower|achieve))", re.I)
BIB = re.compile(r"(?:references|bibliography|参考文献|المراجع)", re.I)
APPENDIX = re.compile(r"(?:appendix|appendices|supplement(?:ary)?(?: materials?)?|附录|ملحق)(?:\b|[A-Z0-9])", re.I)
EXTRA = re.compile(r"\b(?:test|holdout)\b.{0,70}\b(?:select\w*|tun\w*|checkpoint)\b|"
                   r"\b(?:select\w*|tun\w*|checkpoint)\b.{0,70}\b(?:test|holdout)\b|"
                   r"الدقة|تحسن|انخفض|نقترح|نثبت|زمن الاستجابة|نسبة الخطأ|成本|延迟", re.I)


def spans(line, *, all_chunks=False):
    start = 0
    for end, following in [(m.start(), m.end()) for m in BOUNDARY.finditer(line)] + [(len(line), len(line))]:
        chunk = line[start:end]
        if chunk.strip() and (all_chunks or SIGNAL.search(chunk) or EXTRA.search(chunk) or role(chunk) in ("relation","qualified","generalization")):
            yield start + len(chunk) - len(chunk.lstrip()), start + len(chunk.rstrip())
        start = following


def scan(log, lines, *, reference=True, abstract=False):
    from hashlib import sha256
    source = log.audit.get("source") or sha256("\n".join(lines).encode()).hexdigest()
    tex = any(TEX.search(line) for line in lines)
    cleaned = list(clean(lines)) if tex else lines
    terms = {c.id: set(TOKEN.findall(c.text.casefold())) for c in log.claims}
    anchors = defaultdict(list)
    for key, data in log.audit.get("dossiers", {}).items():
        for section in data["record"]["sections"]:
            if "line" in section:
                anchors[section["line"]].append((key, section["quote"].splitlines()[0].strip()))
    candidates, secondary = [], []
    # Abstract mode requires sentence boundaries, never infer them from wrapped PDF lines.
    abstract = abstract or log.audit.get("profile",{}).get("abstract",False)
    order = {i:j for j,i in enumerate(i for i,line in enumerate(cleaned,1) if line.strip())}
    bibliography = False
    for i, line in enumerate(cleaned, 1):
        header = re.sub(r"^\s*(?:#+\s*|\\(?:section|chapter)\*?\{)", "", normalize_tex(line)).strip(" }\t")
        if (bibliography_heading(line) or BIB.fullmatch(header)
                or re.match(r"^\s*#*\s*(?:参考文献|المراجع)\s*$", header)):
            bibliography = True
            continue
        if (appendix_heading(line) or header == r"\appendix"
                or re.match(r"^\s*#*\s*(?:附录|ملحق)\b", header)):
            bibliography = False
        if bibliography:
            continue
        # Conservatively avoid exact links if TeX cleaning shifted the visible columns.
        previous = set(spans(line))
        if abstract and line.strip():
            use = abstract_score(line,order[i],len(order)) >= THRESHOLD
            # A cue may cover the method but omit the outcome. Keep full context.
            chunks = [(len(line)-len(line.lstrip()),len(line.rstrip()))]
        else:
            chunks = list(spans(line,all_chunks=True))
        for start, end in chunks:
            excerpt = line[start:end]
            known = bool(previous) if abstract else (start,end) in previous
            if not abstract:
                use = body_claim(excerpt,known)
            if not use and not known:
                continue
            exact, partial = set(), set()
            for key, quote in anchors[i]:
                if (quote and lines[i-1][start:end] == excerpt and quote in excerpt
                        and lines[i-1].count(quote) == 1):
                    exact.add(key)
                else:
                    partial.add(key)
            uid = sha256(f"{source}/{i}/{start}/{end}/{excerpt}".encode()).hexdigest()[:24]
            tokens = set(TOKEN.findall(excerpt.casefold()))
            if not exact and not partial and re.fullmatch(
                    r"independent (?:researcher|scholar|scientist)", excerpt.strip(), re.I):
                use = False
            queue = candidates if use else secondary
            queue.append(dict(id=uid, role=role(excerpt),
                                   reference=calibration(line) if reference and line.strip()==excerpt else None, line=i, start=start, end=end, excerpt=excerpt if abstract else excerpt[:400],
                                   anchored_claims=sorted(exact), same_line_only=sorted(partial-exact),
                                   exclusion=log.audit.get("screen_exclusions", {}).get(uid),
                                   possible_links=[k for k, words in terms.items() if tokens & words]))
    from science import normal_pairs
    primary_lines = {row["line"] for row in candidates}
    other_lines = {row["line"] for row in secondary} - primary_lines
    from availability import audit as availability_audit
    return dict(candidates=candidates, secondary=secondary,
                workload=dict(primary_lines=len(primary_lines), secondary_only_lines=len(other_lines),
                              unique_lines=len(primary_lines | other_lines)),
                priority=[r["id"] for r in candidates if r["role"] in ("relation","qualified") and not r["exclusion"]],
                normal_pairs=[dict(line=i,quote=m.group()) for i,line in enumerate(cleaned,1)
                              for m in normal_pairs(line)], latex=lint(cleaned) if tex else [],
                latex_status=dict(status="checked", reason=None) if tex else dict(status="skipped", reason="no TeX source"),
                availability=availability_audit(cleaned),
                unanchored_lines=sorted({r["line"] for r in candidates + secondary
                                         if not r["anchored_claims"] and not r["exclusion"]}))


def reading_units(lines, size=32):
    """Include appendices and non-matching text regardless of search hits."""
    for i in range(0,len(lines),size):
        block=lines[i:i+size]
        if any(line.strip() for line in block):
            yield i+1,block


def trace_index(lines):
    """Reading prompts only. Distant occurrences do not establish an error."""
    symbols, panels = defaultdict(list), defaultdict(list)
    comparisons, citations = [], []
    for number, text in enumerate(lines, 1):
        for symbol in set(re.findall(r"\b[A-Za-z]_\{?[a-zA-Z0-9]+\}?", text)):
            symbols[symbol.rstrip("}").replace("{","")].append(number)
        for label in set(re.findall(r"\b(?:fig(?:ure)?\.?|table)\s*\d+[a-z]?", text, re.I)):
            panels[re.sub(r"fig(?:ure)?\.?\s*", "fig", label.lower()).replace(" ", "")].append(number)
        if re.search(r"\b(?:higher|lower|increas\w*|decreas\w*|improv\w*|degrad\w*|ablation|worse|better)\b", text, re.I):
            comparisons.append(number)
        if re.search(r"\\cite\w*\{|\[\d+(?:[,–-]\s*\d+)*\]", text):
            citations.append(number)
    return dict(symbols=dict(symbols), figures_and_tables=dict(panels),
                comparisons=comparisons, citations=citations)
