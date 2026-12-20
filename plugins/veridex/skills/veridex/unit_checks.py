"""Case-sensitive symbols for literal engineering quantities. Never infer dimensions."""
from decimal import Decimal
import re

UNITS = {}
for dimension in ("s","W","V","A","Hz","Pa","J","N","F","H","Ω","K","m","g","B","b","L","C","T","eV","Wh","mol","rad"):
    for prefix, exponent in {"":0,"f":-15,"p":-12,"n":-9,"μ":-6,"µ":-6,"u":-6,"m":-3,"k":3,"M":6,"G":9,"T":12}.items():
        UNITS[prefix+dimension] = (dimension, Decimal(10)**exponent)
for dim in ("B","b"):
    for i, prefix in enumerate(("Ki","Mi","Gi","Ti"), 1):
        UNITS[prefix+dim]=(dim, Decimal(1024)**i)
for name in ("min","minute","minutes","h","hour","hours","second","seconds"):
    UNITS[name]=("s",Decimal(60 if name.startswith("min") else 3600 if name.startswith("h") else 1))
for name in ("°C","°F","dB","rpm","m/s","m/s²","km/h","N·m","kg/m³","bit/s","B/s","Gb/s","GB/s","MB/s","Mb/s"):
    UNITS[name]=(name,Decimal(1))
UNITS["cm"]=("m",Decimal(".01"))
for name, sym in {"watt":"W","volt":"V","ampere":"A","amp":"A","joule":"J","meter":"m","metre":"m",
                  "gram":"g","byte":"B","bit":"b","second":"s","pascal":"Pa","newton":"N","hertz":"Hz"}.items():
    for term, prefix in {"":"","femto":"f","pico":"p","nano":"n","micro":"µ","milli":"m","kilo":"k","mega":"M","giga":"G","tera":"T"}.items():
        for suffix in ("","s"):
            UNITS[term+name+suffix] = UNITS[prefix+sym]
for alias, symbol in {"sec":"s","secs":"s","mins":"min","hr":"h","hrs":"h",
                      "msec":"ms","usec":"us","nsec":"ns","psec":"ps","fsec":"fs"}.items():
    UNITS[alias] = UNITS[symbol]
PRODUCT = {("V","A"):"W", ("W","s"):"J", ("m/s","s"):"m", ("A","s"):"C", ("Ω","A"):"V"}
PRODUCT.update({(b,a):c for (a,b),c in list(PRODUCT.items())})
QUOTIENT = {(c,b):a for (a,b),c in PRODUCT.items()}
SYMBOL = "(?-i:"+"|".join(map(re.escape,sorted(UNITS,key=len,reverse=True)))+r")(?![\w/·²³])"
# Preserve unknown compound or mixed-case symbols instead of silently dropping them.
UNKNOWN = r"(?-i:(?:[a-zA-ZµμΩ°]+(?:[·/][a-zA-ZµμΩ°]+)+[²³]?|[a-zµμ]?[A-Z][a-zA-ZΩ]{0,5}|[a-zA-Z]+[²³]))(?!\w)"
UNIT = f"(?:{SYMBOL}|{UNKNOWN})"


PERCENT = r"(?:%|(?i:percent)\b)"
CONTINUATION = re.compile(
    rf"\s+{SYMBOL}|"
    r"\s*(?:(?:[/·⋅*^]|(?i:per)\s+(?:\d+(?:\.\d+)?\s*)?)\s*[a-zA-ZµμΩ°]+(?:[⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺]+)?|"
    r"[⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺]+|\^\s*[-+]?\d+|[/·⋅*^])")


def compact_units(text):
    """Keep spaced compound symbols together without absorbing numeric divisors."""
    return re.sub(r"(?<=[a-zA-ZµμΩ°])\s*([·/])\s*(?=[a-zA-ZµμΩ°])", r"\1", text)


def scaled(value, unit):
    dimension, factor = UNITS.get(unit, (unit, Decimal(1)))
    return Decimal(value)*factor, dimension


def binary(m):
    """Return expected value in the stated result unit or raise for incompatible units."""
    if m["open"].count("(") != m["close"].count(")"):
        raise ValueError("unbalanced binary expression")
    a,u = scaled(m["a"],m["u"])
    b,v = scaled(m["b"],m["v"])
    op = m["op"].lower()
    out = m["out"]
    if (out or m["percent"]) and CONTINUATION.match(m.string,m.end()):
        raise ValueError("unsupported compound result unit")
    if any(symbol and symbol not in UNITS for symbol in (m["u"],m["v"],out)):
        raise ValueError("unrecognized unit")
    if op in ("/","÷","divided by"):
        if not b:
            raise ValueError("division by zero")
        if u != v and v and (u,v) not in QUOTIENT:
            raise ValueError("check compound dimensions explicitly")
        value, dimension = a/b, (None if u == v else QUOTIENT.get((u,v),u))
    elif op in ("*","×","times"):
        if u and v and (u,v) not in PRODUCT:
            raise ValueError("check product dimensions explicitly")
        value, dimension = a*b, PRODUCT.get((u,v),u or v)
    else:
        if u != v:
            raise ValueError("incompatible operand units")
        value, dimension = (a+b if op in ("plus","+") else a-b),u
    if m["percent"]:
        if dimension or out:
            raise ValueError("percentage needs a dimensionless ratio")
        return value*100
    if not out and dimension and (m["u"]==m["v"] or not (u and v)):
        # Never inherit the input scale through an unparsed output suffix.
        suffix = re.match(r"\s*([^\W\d_]+)", m.string[m.end():])
        if suffix and suffix[1].lower() not in {
            "and","or","but","with","without","for","to","at","on","in","from","as","per",
            "is","was","which","when","after","before","under","by","of","while","versus","vs"
        }:
            raise ValueError("unrecognized result unit")
        out = m["u"] or m["v"]
    factor, target = scaled(1,out)
    if target != dimension:
        raise ValueError("incompatible result unit")
    return value/factor
