"""Bounded literal comparisons and numeric provenance. No evaluation of Python code."""
import ast
from collections import Counter
from decimal import Decimal
from fractions import Fraction
import re

from prose_math import NUM, TIME, parsed
from heading_rules import normalize_tex
from unit_checks import UNIT, binary, scaled, compact_units, PERCENT, CONTINUATION

# Capture whole arithmetic runs, never evaluate just the last binary operation.
EQUATION = re.compile(
    rf"(?<![\w.*/+−-])(?P<expr>[\d.(+−-][\d.() \t+*/×÷−-]{{0,199}}?)\s*"
    r"(?P<op>==|<=|>=|≤|≥|=|<|>|≈)\s*"
    r"(?P<r>[\d.(+−-](?:[\d.() \t+*/×÷−-]{0,198}[\d)])?)(?!\d|\.\d|[eE][+-]?\d)"
    rf"(?P<pct>\s*{PERCENT})?")
DIRECTION = re.compile(
    rf"\b(rose|grew|increased|fell|decreased|dropped|declined) from\s+({NUM})\s*({TIME}|%)?"
    rf"\s+to\s+({NUM})(?!\d|\.\d)\s*({TIME}|%)?",re.I)


def literal(expr):
    expr = expr.strip().replace("×","*").replace("÷","/").replace("−","-")
    tree = ast.parse(expr,mode="eval")
    if sum(1 for _ in ast.walk(tree)) > 80:
        raise ValueError("Too many terms")

    def visit(node):
        if isinstance(node,ast.Constant) and type(node.value) in (float,int):
            return Fraction(ast.get_source_segment(expr,node))
        if isinstance(node,ast.UnaryOp) and isinstance(node.op,(ast.UAdd,ast.USub)):
            value = visit(node.operand)
            return -value if isinstance(node.op,ast.USub) else value
        if isinstance(node,ast.BinOp):
            a,b = visit(node.left),visit(node.right)
            if isinstance(node.op,ast.Add):
                return a+b
            if isinstance(node.op,ast.Sub):
                return a-b
            if isinstance(node.op,ast.Mult):
                return a*b
            if isinstance(node.op,ast.Div):
                return a/b
        raise ValueError("Unsupported expression")
    return visit(tree.body)


def partial(line, start):
    """Do not read a numeric suffix of a symbolic expression as a new equation."""
    before = line[:start].rstrip()
    return (before.endswith(("*","/","×","÷","+","-","−")) or
            (line[start] in "+-−" and re.search(r"\b[a-zA-Z]$",before)))


RESULT_UNIT = re.compile(r"\s*"+UNIT)


def equations(line):
    from arithmetic import matches
    for m in EQUATION.finditer(line):
        expr = m["expr"]
        if partial(line,m.start()) or not re.search(r"\d",expr):
            continue
        try:
            x = literal(expr)
            y = literal(m["r"])
        except (ValueError,SyntaxError):
            continue
        except ZeroDivisionError:
            yield m,False
            continue
        if CONTINUATION.match(line,m.end()) or RESULT_UNIT.match(line,m.end()):
            yield m,False
            continue
        if m["pct"]:
            x *= 100
        ops = {"<":x<y,">":x>y,"≤":x<=y,"<=":x<=y,"≥":x>=y,">=":x>=y}
        if m["op"] in ops:
            yield m,ops[m["op"]]
        elif re.fullmatch(NUM,m["r"]):
            yield m,matches(Decimal(x.numerator)/Decimal(x.denominator),m["r"])
        else:
            yield m,x==y


def conflicts(line):
    from arithmetic import timing
    for verb,a,u,b,v in DIRECTION.findall(line):
        if "%" in (u,v) and u and v and u!=v:
            continue
        delta = timing(b,v or u)-timing(a,u or v)
        if (delta<=0 if verb.lower() in ("rose","grew","increased") else delta>=0):
            yield "direction conflicts with endpoints"


TOKEN = re.compile(rf"(?<![\w.])({NUM}(?:[eE][+-]?\d{{1,3}})?)(?!\d|\.\d|[eE][+-]?\d)\s*({PERCENT}|percentage points?\b|pp\b|{UNIT})?",re.I)


def normalize(text):
    text = normalize_tex(text).replace("−","-")
    text = text.replace("\u00a0"," ").replace("\u202f"," ").replace("\u2009"," ")
    return re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))","",compact_units(text))


def quantities(text,derived=()):
    for m in TOKEN.finditer(text):
        if m.start(1) in derived:
            continue
        unit = m[2] or ""
        if unit.casefold()=="percent":
            unit = "%"
        if unit.casefold().startswith("percentage") or unit.casefold()=="pp":
            unit = "pp"
        tail = CONTINUATION.match(text,m.end()) if unit else None
        if tail and not re.match(r"\s*[/·*]\s*[+-]?[.\d]",text[m.end():]):
            addition = tail.group()
            if addition[:1].isspace():
                unit = unit + " " + addition.strip()
            else:
                unit = unit + addition
        yield scaled(m[1],unit)


def located_quotes(lines,anchors):
    """Union overlapping source intervals. Equal observations on distinct rows survive."""
    from research_checks import normalized
    rows = [normalized(t) for t in lines]
    offsets = []
    pos = 0
    for row in rows:
        offsets.append(pos)
        pos += len(row)+1
    text = " ".join(rows)
    spans = []
    for anchor in anchors:
        line = anchor.get("line")
        quote = normalized(anchor.get("quote",""))
        if not quote or not line or not 1 <= line <= len(rows):
            continue
        left = offsets[line-1]
        start = text.find(quote,left,left+len(rows[line-1])+len(quote)-1)
        if start>=0:
            spans.append((start,start+len(quote)))
    merged = []
    for start,end in sorted(spans):
        if merged and start<merged[-1][1]:
            merged[-1]=(merged[-1][0],max(merged[-1][1],end))
        else:
            merged.append((start,end))
    return [text[a:b] for a,b in merged]


def grounded(statement,quotes,*,located=False):
    """Consume each cited observation once, excluding locally recomputed results."""
    from arithmetic import matches, EXPRESSION, CHANGE, LEADING_CHANGE
    from arithmetic import verified_disputes
    quotes = [normalize_tex(q) for q in quotes]
    line = normalize(verified_disputes(normalize_tex(statement), quotes))
    from percent_math import invalid_percent_sums
    if invalid_percent_sums(line):
        return False
    derived = {m.start("r") for _,_,_,m,x in parsed(line) if x is not None and matches(x,m["r"])}
    checked = list(equations(line))
    if any(not ok for _,ok in checked):
        return False
    derived.update(m.start("r") for m,ok in checked
                   if ok and m["op"] in ("=","==","≈") and re.fullmatch(NUM,m["r"]))
    if CHANGE.search(line) or LEADING_CHANGE.search(line):
        from arithmetic import problems
        if any(problems(line)):
            return False
    derived.update(m.start(3) for m in CHANGE.finditer(line))
    derived.update(m.start(2) for m in LEADING_CHANGE.finditer(line))
    # The export arithmetic gate independently checks binary operations with units.
    for m in EXPRESSION.finditer(line):
        if not (m["out"] or m["percent"]) and any(eq.start() <= m.start() < eq.end() for eq,_ in checked):
            continue
        try:
            if not matches(binary(m), m["r"]):
                return False
        except ValueError:
            return False
        derived.add(m.start("r"))
    from research_checks import RANGE
    passages = [normalize(quote) for quote in quotes]
    if not located:
        passages = set(passages)
    ranges = {tuple(quantities(m.group())) for q in passages for m in RANGE.finditer(q)}
    if ranges and any(tuple(quantities(m.group())) not in ranges for m in RANGE.finditer(line)):
        return False
    available = Counter(q for quote in passages for q in quantities(quote))
    needed = Counter(quantities(line,derived))
    return bool(needed) and not (needed-available)
