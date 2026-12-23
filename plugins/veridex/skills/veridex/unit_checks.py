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
for name in ("°C","°F","delta_°C","delta_°F","dB","dBm","dBW","rpm","m/s","m/s²","km/h","N·m","kg/m³","bit/s","B/s","Gb/s","GB/s","MB/s","Mb/s"):
    UNITS[name]=(name,Decimal(1))
UNITS["delta_°C"]=("°C",Decimal(1))
UNITS["delta_°F"]=("°F",Decimal(1))
OFFSET_UNITS = {"°C", "°F"}
DELTA_UNITS = {"delta_°C": "°C", "delta_°F": "°F"}
LOG_UNITS = {"dB", "dBm", "dBW"}
NONLINEAR_UNITS = OFFSET_UNITS | set(DELTA_UNITS) | LOG_UNITS
UNITS["cm"]=("m",Decimal(".01"))
# Explicit area units let literal length-by-length products be checked.
UNITS["m²"]=("m²",Decimal(1))
UNITS["cm²"]=("m²",Decimal("0.0001"))
UNITS["mm²"]=("m²",Decimal("0.000001"))
UNITS["km²"]=("m²",Decimal("1000000"))
for name, sym in {"watt":"W","volt":"V","ampere":"A","amp":"A","joule":"J","meter":"m","metre":"m",
                  "gram":"g","byte":"B","bit":"b","second":"s","pascal":"Pa","newton":"N","hertz":"Hz"}.items():
    for term, prefix in {"":"","femto":"f","pico":"p","nano":"n","micro":"µ","milli":"m","kilo":"k","mega":"M","giga":"G","tera":"T"}.items():
        for suffix in ("","s"):
            UNITS[term+name+suffix] = UNITS[prefix+sym]
for alias, symbol in {"sec":"s","secs":"s","mins":"min","hr":"h","hrs":"h",
                      "msec":"ms","usec":"us","nsec":"ns","psec":"ps","fsec":"fs"}.items():
    UNITS[alias] = UNITS[symbol]
PRODUCT = {("V","A"):"W", ("W","s"):"J", ("m/s","s"):"m", ("A","s"):"C", ("Ω","A"):"V",
           ("m","m"):"m²"}
PRODUCT.update({(b,a):c for (a,b),c in list(PRODUCT.items())})
QUOTIENT = {(c,b):a for (a,b),c in PRODUCT.items()}
SYMBOL = "(?-i:"+"|".join(map(re.escape,sorted(UNITS,key=len,reverse=True)))+r")(?![\w/·²³])"
# Preserve unknown compound or mixed-case symbols instead of silently dropping them.
UNKNOWN = r"(?-i:(?:[a-zA-ZµμΩ°]+(?:[·/][a-zA-ZµμΩ°]+)+[²³]?|[a-zµμ]?[A-Z][a-zA-ZΩ]{0,5}|[a-zA-Z]+[²³]))(?!\w)"
UNIT = f"(?:{SYMBOL}|{UNKNOWN})"

PERCENT = r"(?:%|(?i:percent)\b)"
CONTINUATION = re.compile(
    rf"\s+{SYMBOL}(?:[⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺]+|\^\s*[-+]?\d+|-\d+)?|"
    r"\s*(?:(?:[/·⋅*^]|(?i:per)\s+(?:\d+(?:\.\d+)?\s*)?)\s*[a-zA-ZµμΩ°]+(?:[⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺]+|\^\s*[-+]?\d+|-\d+)?|"
    r"[⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺]+|\^\s*[-+]?\d+|[/·⋅*^])")

_SUPERSCRIPT = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺", "0123456789-+")
_WORD_PREFIXES = {"femto":"f","pico":"p","nano":"n","micro":"µ","milli":"m","kilo":"k",
                  "mega":"M","giga":"G","tera":"T"}
_WORD_NAMES = {"watt":"W","volt":"V","ampere":"A","amp":"A","joule":"J","meter":"m","metre":"m",
               "gram":"g","byte":"B","bit":"b","second":"s","pascal":"Pa","newton":"N","hertz":"Hz"}
_UNIT_ALIASES = {"sec":"s","secs":"s","mins":"min","hr":"h","hrs":"h",
                 "msec":"ms","usec":"us","nsec":"ns","psec":"ps","fsec":"fs",
                 "percent":"%","percentage":"%"}
for _term, _prefix in {"":"","femto":"f","pico":"p","nano":"n","micro":"µ","milli":"m","kilo":"k","mega":"M","giga":"G","tera":"T"}.items():
    for _name, _sym in _WORD_NAMES.items():
        for _suffix in ("","s"):
            _UNIT_ALIASES[_term+_name+_suffix] = _prefix+_sym
# "second" and "seconds" are already covered by _WORD_NAMES; hour/minute aliases.
for _w, _s in (("hour","h"),("hours","h"),("minute","min"),("minutes","min"),("liter","L"),
               ("liters","L"),("litre","L"),("litres","L")):
    _UNIT_ALIASES[_w] = _s
for _k in ("ns","us","µs","μs","ms","s","min","minute","minutes","h","hour","hours","kg","g",
           "mm","cm","m","km","ml","mL","L","W","mW","V","mV","A","mA","Hz","kHz","MHz","GHz",
           "Pa","kPa","J","kJ","N","K","B","KB","MB","GB","b","kb","Mb","Gb"):
    if _k in UNITS:
        _UNIT_ALIASES.setdefault(_k, _k)

def compact_units(text):
    """Keep spaced compound symbols together without absorbing numeric divisors."""
    return re.sub(r"(?<=[a-zA-ZµμΩ°])\s*([·/])\s*(?=[a-zA-ZµμΩ°])", r"\1", text)


def _format_factor(atom, exponent):
    if exponent == 1:
        return atom
    if exponent == 2:
        return atom+"²"
    if exponent == 3:
        return atom+"³"
    return f"{atom}^{exponent}"


def canonical_unit(unit):
    """Canonicalize equivalent compact/spaced/word/negative-exponent unit forms.

    Never collapses a spaced product ("m s") into an SI prefix ("ms").
    """
    if not isinstance(unit, str):
        return unit
    text = unit.strip().replace("µ", "μ").replace("−", "-")
    if not text:
        return ""
    if text in UNITS:
        return text
    # Superscripts are normalised into caret exponents for parsing.
    text = re.sub(r"[⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺]+",
                  lambda m: "^"+m.group().translate(_SUPERSCRIPT), text)
    text = re.sub(r"\s+per\s+", "/", text, flags=re.I)
    text = re.sub(r"^\s*per\s+", "/", text, flags=re.I)
    text = re.sub(r"\s*([/·*⋅^])\s*", r"\1", text)
    text = re.sub(r"\s+", " ", text).strip()
    if text in UNITS:
        return text
    parts = re.findall(r"[/·*⋅]|[^\s/·*⋅]+", text)
    factors = {}
    order = []
    divide = False
    for part in parts:
        if part in ("/","·","*","⋅"):
            divide = part == "/"
            continue
        atom = part
        exponent = 1
        match = re.fullmatch(r"([A-Za-zμΩ°%]+)(?:\^([+-]?\d+)|-(\d+))?", atom)
        if match:
            atom = match[1]
            if match[2] is not None:
                exponent = int(match[2])
            elif match[3] is not None:
                exponent = -int(match[3])
        atom = _UNIT_ALIASES.get(atom, _UNIT_ALIASES.get(atom.lower(), atom))
        if divide:
            exponent = -exponent
        if atom in factors:
            factors[atom] += exponent
        else:
            factors[atom] = exponent
            order.append(atom)
        divide = False
    num, den = [], []
    for atom in order:
        exponent = factors[atom]
        if exponent > 0:
            num.append(_format_factor(atom, exponent))
        elif exponent < 0:
            den.append(_format_factor(atom, -exponent))
    if num:
        result = "·".join(num)
        if den:
            result += "/" + "·".join(den)
    else:
        result = "1/" + "·".join(den) if den else "1"
    return result if result not in UNITS else result


def scaled(value, unit):
    unit = canonical_unit(unit)
    dimension, factor = UNITS.get(unit, (unit, Decimal(1)))
    return Decimal(value)*factor, dimension


def binary(m):
    """Return expected value in the stated result unit or raise for incompatible units."""
    if m["open"].count("(") != m["close"].count(")"):
        raise ValueError("unbalanced binary expression")
    raw_a, raw_b, raw_out = m["u"], m["v"], m["out"]
    cu = canonical_unit(raw_a) if raw_a else ""
    cv = canonical_unit(raw_b) if raw_b else ""
    co = canonical_unit(raw_out) if raw_out else ""
    op = m["op"].lower()
    a,u = scaled(m["a"],m["u"])
    b,v = scaled(m["b"],m["v"])
    out = raw_out
    if (out or m["percent"]) and CONTINUATION.match(m.string,m.end()):
        raise ValueError("unsupported compound result unit")
    if any(symbol and canonical_unit(symbol) not in UNITS for symbol in (raw_a,raw_b,raw_out)):
        raise ValueError("unrecognized unit")
    units_in = {x for x in (cu, cv) if x}
    if units_in & LOG_UNITS or co in LOG_UNITS:
        raise ValueError("logarithmic units require explicit linear conversion, not ordinary arithmetic")
    if units_in & NONLINEAR_UNITS or co in NONLINEAR_UNITS:
        if op in ("/", "÷", "divided by", "*", "×", "times"):
            raise ValueError("offset temperature units require delta_ units and cannot be multiplied or divided")
        if cu in OFFSET_UNITS and cv in OFFSET_UNITS:
            raise ValueError("offset temperature units require delta_ units and linear conversion")
        if cu in OFFSET_UNITS or cv in OFFSET_UNITS:
            # One absolute operand and one delta operand. Addition is symmetric;
            # subtraction is allowed only as absolute - delta.
            if cu in OFFSET_UNITS and cv in DELTA_UNITS and DELTA_UNITS[cv] == cu:
                pass
            elif cv in OFFSET_UNITS and cu in DELTA_UNITS and DELTA_UNITS[cu] == cv:
                if op in ("minus", "-"):
                    raise ValueError("offset temperature units require delta_ units and linear conversion")
            else:
                raise ValueError("incompatible temperature delta units")
            if not out:
                out = raw_a if cu in OFFSET_UNITS else raw_b
            if canonical_unit(out) not in OFFSET_UNITS or canonical_unit(out) not in (cu if cu in OFFSET_UNITS else cv,):
                raise ValueError("offset temperature arithmetic must produce an absolute temperature")
        elif cu in DELTA_UNITS and cv in DELTA_UNITS:
            if DELTA_UNITS[cu] != DELTA_UNITS[cv]:
                raise ValueError("incompatible temperature delta units")
            if op in ("minus", "-"):
                raise ValueError("subtracting delta units requires explicit handling")
            if out and canonical_unit(out) not in DELTA_UNITS:
                raise ValueError("temperature delta arithmetic must produce a delta unit")
        elif co in NONLINEAR_UNITS:
            raise ValueError("offset temperature units require delta_ units and linear conversion")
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
