"""Bounded literal comparisons and numeric provenance. No evaluation of Python code."""
import ast
from collections import Counter
from decimal import Decimal
from fractions import Fraction
import re

from prose_math import NUM, TIME, parsed

# Capture whole arithmetic runs, never evaluate just the last binary operation.
EQUATION = re.compile(
    rf"(?<![\w.*/+−-])(?P<expr>[\d.(+−-][\d.() \t+*/×÷−-]{{0,199}}?)\s*"
    r"(?P<op>==|<=|>=|≤|≥|=|<|>|≈)\s*"
    r"(?P<r>[\d.(+−-](?:[\d.() \t+*/×÷−-]{0,198}[\d)])?)(?!\d|\.\d|[eE][+-]?\d)"
    r"(?P<pct>\s*%)?")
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


TOKEN = re.compile(rf"(?<![\w.])({NUM}(?:[eE][+-]?\d{{1,3}})?)(?!\d|\.\d|[eE][+-]?\d)\s*({TIME}|%|percentage points?\b|pp\b)?",re.I)


def normalize(text):
    return re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))","",text.replace("−","-"))


def quantities(text,derived=()):
    from arithmetic import timing
    for m in TOKEN.finditer(text):
        if m.start(1) in derived:
            continue
        unit = (m[2] or "").lower()
        if unit and unit not in ("%", "pp") and not unit.startswith("percentage"):
            yield timing(m[1],unit),"time"
        else:
            yield Decimal(m[1]),("pp" if unit.startswith("percentage") else unit)


def grounded(statement,quotes):
    """Consume each cited observation once, excluding locally recomputed results."""
    from arithmetic import matches, EXPRESSION, CHANGE, LEADING_CHANGE
    line = normalize(statement)
    derived = {m.start("r") for _,_,_,m,x in parsed(line) if x is not None and matches(x,m["r"])}
    checked = list(equations(line))
    derived.update(m.start("r") for m,ok in checked
                   if ok and m["op"] in ("=","==","≈") and re.fullmatch(NUM,m["r"]))
    derived.update(m.start(3) for m in CHANGE.finditer(line))
    derived.update(m.start(2) for m in LEADING_CHANGE.finditer(line))
    # The export arithmetic gate independently checks binary operations with units.
    for m in EXPRESSION.finditer(line):
        if any(eq.start() <= m.start() < eq.end() for eq,_ in checked):
            continue
        if m["u"] == m["v"] or m["op"] in ("/","÷","divided by"):
            derived.add(m.start("r"))
    from research_checks import RANGE
    passages = {normalize(quote) for quote in quotes}
    ranges = {tuple(quantities(m.group())) for q in passages for m in RANGE.finditer(q)}
    if ranges and any(tuple(quantities(m.group())) not in ranges for m in RANGE.finditer(line)):
        return False
    available = Counter(q for quote in passages for q in quantities(quote))
    needed = Counter(quantities(line,derived))
    return bool(needed) and not (needed-available)
