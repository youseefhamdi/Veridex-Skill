"""Extract unambiguous quantitative relations from prose without evaluating code."""
from decimal import Decimal
import re

# Bound noun phrases so separate clauses and separate quantities do not get joined.
NUM = r"[-+]?(?:\d+(?:\.\d+)?|\.\d+)"
A, B, R = (rf"(?P<{key}>{NUM})(?![\d]|\.\d|,\d|[eE][+-]?\d)" for key in "abr")
NOUN = r"(?:[a-z][a-z-]*\s+){0,3}"
PERCENT = r"\s*(?:%|percent\b)"
POINTS = r"\s*(?:percentage[ -]points?|pp)\b"
YIELDS = r"(?:is|was|equals?|yields?|give[s]?|total(?:s|ed)?|amounts? to|comes? to|makes?)"
TIME = r"(?:ns|[µμu]s|ms|s|seconds?|minutes?|min|hours?|h)\b"
RULES = [
    ("share", rf"{A}\s+(?:out of|of)\s+{B}\s+{NOUN}[a-z-]+(?:,\s*or|\s+(?:represent|equal|constitute)s?)\s+{R}{PERCENT}"),
    ("mean", rf"\b(?:arithmetic mean|mean|average) of\s+{A}\s*(?P<unit>{TIME})\s+and\s+{B}\s*(?P=unit)\s+{YIELDS}\s+{R}\s*(?P=unit)\b"),
    ("mean", rf"\b(?:arithmetic mean|mean|average) of\s+{A}\s+and\s+{B}\s+{YIELDS}\s+{R}"),
    ("sum", rf"\bn\s*=\s*{A}\s+and\s+n\s*=\s*{B}\s*\)?\s+for a total of\s+{R}"),
    ("product", rf"{A}\s+(?P<item>[a-z-]+)\s+(?:were run )?at (?:each of )?{B}\s+[a-z-]+\s+(?:\(|produce[s]?\s+|yield[s]?\s+){R}\s+(?P=item)\b"),
    ("ratio", rf"\blarger\s+[a-z-]+\s*\({A}\)\s+(?:is|was)\s+{R}\s+times the smaller (?:one|[a-z-]+)\s*\({B}\)"),
    ("up_relative", rf"\bfrom\s+{A}\s*%?\s+to\s+{B}\s*%?\s+represents?\s+{R}{PERCENT}\s+(?:growth|increase)"),
    ("up_points", rf"{A}%\s*(?:→|->)\s*{B}%\s*\(\s*{R}{POINTS}"),
    ("saving", rf"\bfrom\s+{A}\s*(?P<u>{TIME})?\s+to\s+{B}\s*(?P<v>{TIME}),?\s+saving\s+{R}\s*(?P<w>{TIME})"),
    ("share", rf"\b(?:out )?of\s+{B}\s+{NOUN}[a-z-]+,\s*{A}(?:\s+[a-z-]+){{0,4}}\s*\(\s*{R}{PERCENT}\s*\)"),
    ("share", rf"{A}\s+(?:out of|of)\s+{B}(?:\s+[a-z-]+){{0,3}}\s*\(\s*{R}{PERCENT}\s*\)"),
    ("share", rf"{A}\s+(?:out of|of)\s+{B}\s+(?:corresponds? to|represents?|equals?|is)\s+{R}{PERCENT}"),
    ("sum", rf"\b(?:sum|total) of\s+{A}\s+and\s+{B}\s+{YIELDS}\s+{R}"),
    ("sum", rf"{A}\s+and\s+{B}\s+(?:together\s+)?(?:total(?:s|ed)?|add up to|sum to|combine to give)\s+{R}"),
    ("gap", rf"\b(?:absolute\s+)?(?:gap|difference) between\s+{A}\s+and\s+{B}\s+{YIELDS}\s+{R}"),
    ("product", rf"{A}\s+{NOUN}[a-z-]+\s+(?:with|of|containing)\s+{B}\s+{NOUN}[a-z-]+\s+each,?\s+{YIELDS}\s+{R}"),
    ("product", rf"\bproduct of\s+{A}\s+and\s+{B}\s+{YIELDS}\s+{R}"),
    ("ratio", rf"\bratio of\s+{A}\s+to\s+{B}\s+{YIELDS}\s+{R}(?!\s*(?:%|percent))"),
]
RANGE = rf"\bfrom\s+{A}\s*%?\s+to\s+{B}\s*%?\s*,?\s*"
for direction, verbs, names in [
    ("up", "adds?|gains?|gaining|increases? by", "improvement|increase|gain|rise"),
    ("down", "loses?|drops? by|decreases? by|falls? by", "decrease|drop|reduction|decline"),
]:
    for unit, suffix in (("points", POINTS), ("relative", PERCENT)):
        RULES.append((direction+"_"+unit, RANGE + rf"(?:{verbs}|(?:an?\s+)?(?:relative\s+)?(?:{names})\s+of)\s+{R}{suffix}"))

PATTERNS = [(kind, re.compile(r"(?<![\w.,])"+expr,re.I)) for kind,expr in RULES]
PERCENT_OF = re.compile(
    rf"(?<![\w.%]){A}\s*{PERCENT}\s+of\s+{B}\s+(?:is|was|equals?|=)\s+"
    rf"{R}(?!\s*%)(?![\w]|\.\d)", re.I)


def parsed(line):
    """Yield operation, operands, stated result, recomputation and matched span."""
    line = re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))", "", line.replace("−", "-"))
    for kind, pattern in PATTERNS:
        for match in pattern.finditer(line):
            a, b = Decimal(match["a"]), Decimal(match["b"])
            if kind == "saving":
                from arithmetic import timing
                value = (timing(a, match["u"] or match["v"]) - timing(b, match["v"])) / timing(1, match["w"])
            elif kind == "mean":
                value = (a+b)/2
            elif kind == "sum":
                value = a+b
            elif kind == "product":
                value = a*b
            elif kind == "gap":
                value = abs(a-b)
            elif kind in ("share","ratio"):
                value = None if not b else a*(100 if kind=="share" else 1)/b
            else:
                value = b-a if kind.startswith("up") else a-b
                if kind.endswith("relative"):
                    value = value*100/a if a>0 else None
            yield kind, a, b, match, value


def relations(line):
    for kind, a, b, match, value in parsed(line):
        yield kind, a, b, match["r"], value, match.group()


def percent_of_errors(line):
    """Return erroneous explicit 'P% of Y is Z' substrings."""
    cleaned = re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))", "", line.replace("−", "-"))
    for match in PERCENT_OF.finditer(cleaned):
        percent, whole, stated = (Decimal(match[k]) for k in ("a", "b", "r"))
        if whole and percent * whole / 100 != stated:
            yield match.group(0)


def quantitative_sentences(text):
    """Route multi-number statements to the host even outside recognized grammar."""
    for sentence in re.split(r"(?<=[.!?])\s+|[;\n]", text or ""):
        if len(re.findall(NUM, sentence)) >= 2:
            yield sentence.strip()
