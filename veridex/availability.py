"""Advisory Data/Code Availability and FAIR statement checks. No network."""
from __future__ import annotations

import re
from hashlib import sha256
from pathlib import Path

HEADING = re.compile(
    r"^\s*(?:#+\s*)?(?:\d+(?:\.\d+)*\.?\s*)?(?:\*{1,2}|_{1,2})?"
    r"(?P<title>data\s+availability(?:\s+statement)?|code\s+availability(?:\s+statement)?|"
    r"data\s+and\s+code\s+availability(?:\s+statement)?|availability\s+of\s+(?:data|code)(?:\s+and\s+code)?)"
    r"(?:\*{1,2}|_{1,2})?\s*(?:[:：]\s*(?P<inline>.*))?$",
    re.IGNORECASE,
)
SECTION_END = re.compile(
    r"^\s*(?:#+\s*)?(?:\d+(?:\.\d+)*\.?\s*)?"
    r"(?:abstract|introduction|methods?|results?|discussion|conclusions?|references|"
    r"acknowledg(?:e)?ments?|funding|competing interests?|conflicts? of interest|"
    r"ethics|author contributions?|supplementary|appendix)\b",
    re.IGNORECASE,
)
_WEAK = re.compile(
    r"\b(?:available\s+(?:up)?on\s+(?:reasonable\s+)?request|upon\s+request|"
    r"from\s+the\s+corresponding\s+author|available\s+from\s+authors?)\b",
    re.IGNORECASE,
)
_DOI = re.compile(r"\b10\.[0-9]{4,9}/[^\s\]\[()<>\"']+", re.IGNORECASE)
_ACCESSION = re.compile(
    r"\b(?:GSE\d+|PRJNA\d+|PRJEB\d+|E-MTAB-\d+|SRP\d+|SRR\d+|SRA\d+|"
    r"PXD\d+|EMPIAR-\d+|Dryad\b|Zenodo\b|Figshare\b|OSF\b|GitHub\b)\b",
    re.IGNORECASE,
)
_URL = re.compile(r"https?://[^\s)>\]\"']+", re.IGNORECASE)
_LICENSE = re.compile(
    r"\b(?:CC[ -]?BY(?:[ -]?NC)?(?:[ -]?SA)?(?:[ -]?ND)?(?:[ -]?\d(?:\.\d)?)?|CC0|MIT|Apache(?:[- ]2\.0)?|"
    r"BSD(?:[- ]\d)?|GPL(?:v?\d)?|LGPL|MPL(?:[- ]2\.0)?|OFL|public domain)\b",
    re.IGNORECASE,
)


def _lines(value):
    if isinstance(value, str):
        return value.splitlines()
    if isinstance(value, (list, tuple)) and all(isinstance(v, str) for v in value):
        return list(value)
    raise ValueError("Supply manuscript text or lines")


def extract_statement(value, kind="data"):
    """Return the availability statement text or None. Never guesses beyond headings."""
    if kind not in ("data", "code"):
        raise ValueError("Use data or code availability")
    lines = _lines(value)
    for index, line in enumerate(lines):
        match = HEADING.match(line)
        if not match:
            continue
        title = match["title"].casefold()
        if kind == "data":
            applies = "data" in title
        else:
            applies = "code" in title
        if not applies:
            continue
        if "data" in title and "code" in title:
            applies = True
        if not applies:
            continue
        inline = (match["inline"] or "").strip()
        if inline:
            return inline
        collected = []
        for following in lines[index + 1:index + 12]:
            if not following.strip():
                if collected:
                    break
                continue
            if HEADING.match(following) or SECTION_END.match(following):
                break
            collected.append(following.strip())
        if collected:
            return " ".join(collected)
    return None


def _audit_one(value, kind):
    statement = extract_statement(value, kind)
    label = "Data" if kind == "data" else "Code"
    if not statement:
        return dict(
            kind=kind, status="missing", statement=None,
            identifiers=[], licenses=[], findings=[f"No {label.lower()} availability statement was found."],
            questions=[f"AUTHOR_INPUT_NEEDED: Provide or locate the {label.lower()} availability statement; absence is a reporting question, not automatic invalidity."],
        )
    findings = []
    weak = bool(_WEAK.search(statement))
    if weak:
        findings.append(f"{label} availability is on request; ask for a persistent identifier, repository and license.")
    dois = [m.group().rstrip(".,;:)]}") for m in _DOI.finditer(statement)]
    accessions = [m.group() for m in _ACCESSION.finditer(statement)]
    urls = [m.group().rstrip(".,;:)]}") for m in _URL.finditer(statement)]
    licenses = sorted({m.group().upper() for m in _LICENSE.finditer(statement)})
    identifiers = list(dict.fromkeys(dois + accessions + urls))
    if not identifiers:
        findings.append(f"No persistent identifier or repository link was recognized in the {label.lower()} availability statement.")
    if not licenses:
        findings.append(f"No license was recognized in the {label.lower()} availability statement.")
    questions = []
    if weak or not identifiers:
        questions.append(f"AUTHOR_INPUT_NEEDED: Confirm where the {label.lower()} deposit lives, its persistent ID and license.")
    status = "weak" if weak else "present"
    return dict(kind=kind, status=status, statement=statement, identifiers=identifiers,
                licenses=licenses, findings=findings, questions=questions)


def audit(value):
    """Return advisory availability report for data and code separately."""
    data = _audit_one(value, "data")
    code = _audit_one(value, "code")
    questions = data["questions"] + code["questions"]
    return dict(
        advisory=True, statement_present=bool(data["statement"] or code["statement"]),
        data=data, code=code, findings=data["findings"] + code["findings"],
        questions=questions,
    )


def tasks(value):
    """Host tasks for availability statements; missing items are questions only."""
    report = audit(value)
    rows = []
    for kind, label in (("data", "Data"), ("code", "Code")):
        section = report[kind]
        rows.append(dict(
            id=f"availability/{kind}",
            status=section["status"],
            instruction=(
                f"Check the {label.lower()} availability statement separately. Identify a persistent "
                "identifier, repository/accession, license and any access restriction. 'Available on request' "
                "is a weak availability statement, not proof of invalidity. If the statement is missing, "
                "return uncertain and an AUTHOR_INPUT_NEEDED question; do not infer a defect. Never crawl repositories or use the network."
            ),
            input=dict(kind=kind, status=section["status"], statement=section["statement"],
                       identifiers=section["identifiers"], licenses=section["licenses"],
                       findings=section["findings"]),
        ))
    return rows


def local_digests(root, entries):
    """Hash declared local dataset/code files for dossier invalidation checks."""
    from dossier import local
    if not isinstance(entries, list):
        raise ValueError("Supply a list of local datasets")
    records = {}
    for row in entries:
        if not isinstance(row, dict):
            raise ValueError("Supply local dataset objects")
        name = row.get("file")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Name a local dataset file")
        data = local(Path(root), name)
        records[name] = sha256(data).hexdigest()
    return records
