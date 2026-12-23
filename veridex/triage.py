"""Local rhetorical cues and counterevidence retrieval. All matches require review."""
import re
from heading_rules import bibliography_heading, normalize_tex

_ROMAN = (
    r"(?=[IVXLCDM])M{0,4}(?:CM|CD|D?C{0,3})"
    r"(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})"
)
_NUMBER = rf"(?:\d+(?:\.\d+)*|{_ROMAN})"
_APPENDIX_TITLES = (
    r"(?:appendix|appendices|"
    r"supplement(?:ary)?(?:\s+(?:materials?|information|data|results?|figures?|tables?))?|"
    r"open\s+science)"
)


def appendix_heading(line):
    """Return True iff *line* is a full-line appendix/supplement heading.

    Accepts numbered and Markdown headings plus the TeX ``\\appendix`` command.
    Does not match ordinary prose that happens to begin with "Appendix".
    """
    if not isinstance(line, str):
        return False
    text = normalize_tex(line).strip()
    if not text:
        return False
    if re.fullmatch(r"\\appendix(?:\s*%.*)?", text):
        return True
    markdown = re.match(r"^(#{1,6})[ \t]+(.*)$", text)
    if markdown:
        text = re.sub(r"[ \t]+#+[ \t]*$", "", markdown[2]).strip()
    text = re.sub(r"(?:\s*\\label\s*\{[^{}]*\})+\s*$", "", text).strip()
    if re.fullmatch(_APPENDIX_TITLES, text, re.I):
        return True
    prefix = re.match(
        rf"^(?:\(\s*(?:{_NUMBER}|[A-Z])\s*\)|(?:{_NUMBER}|[A-Z])[.):]?)\s+(.*)$",
        text, re.I)
    rest = prefix[1].strip() if prefix else text
    return bool(re.fullmatch(
        rf"{_APPENDIX_TITLES}(?:\s+(?:[A-Z]|\d+|{_ROMAN}))?(?:\s*[:.\-–—].*)?",
        rest, re.I))

RELATION = re.compile(
    r"\b(?:caus\w+|affect\w*|influenc\w*|promot\w*|prevent\w*|inhibit\w*|induc\w*|"
    r"regulat\w*|enhanc\w*|lead[s]? to|result[s]? in|depend\w* on|enable\w*|"
    r"associat\w* with|correlat\w*|impact\w*|contribut\w*|predict\w*|"
    r"suggest\w*|indicate\w*|demonstrat\w*|reveal\w*|confirm\w*|show[s]? that|"
    r"essential|important|critical|necessary|sufficient|responsible|"
    r"higher|lower|greater|less|better|worse|superior|more likely)\b|"
    r"يؤدي إلى|يرتبط|يسبب|تشير النتائج|تؤثر|يؤثر|导致|表明|相关", re.I)
MODAL = re.compile(r"\b(?:may|can|could|might|must|likely|potentially|generally|typically|often|usually)\b",re.I)
GENERAL = re.compile(r"\b(?:is|are|has|have|plays?|remains?|requires?|provides?|serves?|represents?|occurs?|exhibits?|includes?|contains?)\b",re.I)
MEASURE = re.compile(r"\d\s*(?:%|×|mg|mm|ms\b)|\bp\s*[<>=]|\b(?:fig(?:ure)?|table)\.?\s*\d|\d\.\d",re.I)
METHOD = re.compile(r"\b(?:were|was)\s+(?:used|collected|prepared|measured|calculated|performed|obtained|determined|conducted|recorded|incubated|stored)\b",re.I)


def role(text):
    if text.rstrip().endswith(("?", "؟")) or METHOD.search(text):
        return "procedure"
    if MEASURE.search(text):
        return "measurement"
    if RELATION.search(text):
        return "relation"
    if MODAL.search(text):
        return "qualified"
    if GENERAL.search(text) and len(text.split()) >= 6:
        return "generalization"
    return "signal"


ABSENCE = re.compile(r"\b(?:no|lacks?|lacking|missing|absence of|omit(?:s|ted)?|without|"
                     r"(?:do|does|did|is|are|was|were) not|fails? to|never)\b|لم يذكر|لا توجد|未报告",re.I)
TOPICS = {
    "uncertainty": r"confidence intervals?|\bCI\b|error bars?|uncertainty|فواصل الثقة",
    "ablation": r"ablation\w*|component removal|leave[- ]one[- ]out|removing (?:the )?component",
    "code": r"source code|\bcode\b|github\.com|implementation repository",
    "baseline": r"baselines?|reference models?|comparators?",
    "sample": r"sample size|number of participants|\bn\s*=\s*\d+",
    "seed": r"random seeds?|\bseeds?\b",
    "ethics": r"ethics approval|institutional review board|\bIRB\b",
    "limitations": r"limitations?|failure cases?",
    "split": r"data splits?|train(?:ing)?[- /]test|held[- ]out",
}
PATTERNS = {k:re.compile(v,re.I) for k,v in TOPICS.items()}


def topics(text):
    return {k for k,p in PATTERNS.items() if p.search(text)}


def counters(assertion, lines):
    if not ABSENCE.search(assertion):
        return []
    target = topics(assertion)
    if not target:
        return []
    found = []
    bibliography=False
    for i,line in enumerate(lines,1):
        if bibliography_heading(line):
            bibliography=True
        if appendix_heading(line):
            bibliography=False
        if bibliography:
            continue
        for sentence in re.split(r"(?<=[.!?])\s+",line):
            common = topics(sentence) & target
            if common and not ABSENCE.search(sentence):
                found.append(dict(line=i,quote=sentence[:400],topics=sorted(common)))
                if len(found)==5:
                    return found
    return found


def priority(assertion, hits, conflict=False):
    return 6*bool(hits) + 5*conflict + 2*bool(ABSENCE.search(assertion))


PROFILES = {
    "engineering": (r"\b(?:sensors?|actuators?|calibration|controllers?|circuits?|tolerances?|mechanical|"
                    r"generators?|finite[- ]element|strain|(?:power|voltage|current) transformers?|solar cells?|photovoltaic|kW|mW|mV)\b",
                    "Check operating envelope, load, calibration, tolerance, stability, failure modes and uncertainty. "
                    "Distinguish simulated performance from bench measurements and field validation."),
    "cs": (r"\b(?:algorithms?|complexity|memory|data structures?|compilers?|distributed|protocols?|"
           r"linear time|runtime|programs?|software|schedulers?|solvers?|concurrency)\b",
           "Check specifications, invariants, boundary inputs, asymptotic versus measured cost, "
           "implementation assumptions, reproducibility and baseline parity."),
    "science": (r"\b(?:spectr(?:um|a|oscopy)|temperature|thermodynamic\w*|uncertaint(?:y|ies)|"
                r"dimensional analysis|spectral|samples?|measurements?|replicates?|experimental data|observations?)\b",
                "Trace physical dimensions, instrument resolution, uncertainty propagation, controls, "
                "independent samples, competing explanations and limits on extrapolation."),
    "security": (r"\b(?:adversar\w*|confidentiality|authorization|authorisation|privacy|tenant|forensic\w*)\b",
                 "Separate research instrumentation from actor permissions. Check the intended policy, actual observation, defensive scope and disclosure record."),
    "systems": (r"\b(?:latency|throughput|allocator|workload|overhead|speed[ -]?up|runtime|cache misses)\b",
                 "Match build, workload, warmup, timing path, trial counts and independent restarts before comparing costs."),
    "clinical": (r"\b(?:patient\w*|clinical|randomized trial|mortality|placebo)\b",
                 "Check allocation, attrition, harms, endpoint timing and absolute denominators."),
    "ml": (r"\b(?:training|classifier|neural network|machine learning|deep learning|dataset|(?<!power )(?<!voltage )(?<!current )transformers?)\b",
           "Trace held-out tuning, duplicate families, baseline parity, seeds and compute."),
    "biology": (r"\b(?:assay|(?<!solar )(?<!fuel )(?<!battery )(?<!memory )(?<!unit )(?<!photovoltaic )cells?|genes?|genetic\w*|genom\w*|protein\w*|mice)\b",
                "Separate biological and technical replicates, batch effects and controls."),
    "causal": (r"\b(?:causal\w*|confound\w*|treatment effect|instrumental variable)\b",
               "Identify estimand, exchangeability, overlap, time order and sensitivity."),
    "theory": (r"\b(?:proof|theorem|lemma|convergence)\b|∀|∃",
               "Check quantifier order, boundary examples and dependence on assumptions."),
}


def domains(text, selected="auto"):
    """Explicit choice sets the primary field. Keep matched specialist checks."""
    text = ' '.join(text.split())
    matched = {name for name, (pattern, _) in PROFILES.items() if re.search(pattern, text, re.I)}
    if selected != "auto":
        if selected not in PROFILES:
            raise ValueError("Unknown review domain")
        matched.add(selected)
    return sorted(matched)


def graph(log):
    edges, tensions = [], []
    for claim in log.claims:
        key = claim.id
        signs = set()
        data = log.audit.get("dossiers",{}).get(key,{}).get("record",{})
        for kind, rows in (("sections",data.get("sections",[])),("clauses",data.get("clauses",[])),
                           ("literature",log.audit.get("literature",{}).get(key,[]))):
            for n,row in enumerate(rows,1):
                if row.get("superseded"):
                    continue
                rel = row.get("relation","context")
                signs.add(rel)
                edges.append(dict(node=f"{key}/{kind}/{n}",relation=rel,claim=key,
                                  provenance={k:row[k] for k in ("line","quote","section","source","version","url","arxiv","passage","text") if k in row}))
        for name,row in log.audit.get("science",{}).get(key,{}).items():
            signs.add(row["status"])
            edges.append(dict(node=f"{key}/science/{name}",claim=key,relation=row["status"],provenance=row["evidence"]))
        if "conflict" in signs or {"supports","contradicts"} <= signs:
            tensions.append(key)
    return dict(source=log.audit["source"],claims={c.id:c.text for c in log.claims},edges=edges,tensions=tensions)


def calibration(sentence):
    # Aggregate sentence counts on the two SciClaim validation papers, title removed.
    # Only for single screened English sentences. Never a probability of correctness.
    if not re.fullmatch(r"[\x00-\x7f]*",sentence) or not re.search(r"[a-zA-Z]",sentence):
        return None
    bucket = role(sentence)
    positives, count = {"relation":(53,88), "qualified":(16,27), "generalization":(26,79),
                        "signal":(8,32), "procedure":(0,8), "measurement":(15,88)}[bucket]
    if count < 20:
        return None
    return dict(bucket=bucket, claims=positives, screened=count,
                reference_rate=round((positives+1)/(count+2),4))


def packet(log, point):
    from audit import fingerprint, points
    item = dict(points(log)).get(point)
    if not item or not point.startswith(("W","RQ")):
        raise ValueError("Choose a current weakness or question")
    return dict(item=fingerprint([log.audit["source"],item.model_dump()]),
                source=log.audit["source"], assertion=item.text)


def adjudicate(log, point, ballots, lines):
    from audit import quoted_span, required
    task = packet(log,point)
    if not isinstance(ballots,list) or len(ballots)!=2:
        raise ValueError("Supply exactly two blinded ballots")
    reviewers = set()
    for vote in ballots:
        if not isinstance(vote,dict) or vote.get("item") != task["item"]:
            raise ValueError("Unmatched ballot")
        if vote.get("verdict") not in ("sustain","withdraw","uncertain"):
            raise ValueError("Unknown adjudication")
        if not all(isinstance(vote.get(k),str) and vote[k].strip() for k in ("reviewer","reason","quote")):
            raise ValueError("Need reviewer pseudonym, reason and quote")
        if type(vote.get("line")) is not int:
            raise ValueError("Supply an evidence line")
        quoted_span(lines,vote["line"],vote["quote"])
        reviewers.add(vote["reviewer"].strip().casefold())
    if len(reviewers)!=2:
        raise ValueError("Require distinct reviewers")
    return dict(item=task["item"], sustained=all(v["verdict"]=="sustain" for v in ballots),
                votes=ballots)
