"""Constrained English counterexamples and arithmetic transformations."""
from decimal import Decimal
import re

# Keep entity names and endpoint qualifiers. Avoid free-form word stemming.
LEAD=re.compile(r"^(?:abstract|results|discussion|table \d+|figure \d+):\s*",re.I)
COUNT=r"(?:[1-9]\d*|one|two|three|four|five|six|seven|eight|nine|ten|some|several)"
CHANGE=r"(rose|fell|increased|decreased|declined|grew|dropped)"
NUMBER=r"(\d{1,10}(?:\.\d{1,8})?)"


def canonical(text):
    return LEAD.sub("", " ".join(text.casefold().strip(" .!?").split()))


def regular_past(v):
    irregular = {"have": "had", "find": "found", "show": "showed", "see": "saw", "do": "did", "give": "gave", "run": "ran"}
    if v in irregular:
        return irregular[v]
    if v.endswith("e"):
        return v+"d"
    if re.search("[^aeiou]y$",v):
        return v[:-1]+"ied"
    return v+"ed"


def negatives(s):
    s = re.sub(r"\b(does|do|did|is|are|was|were|has|have|had)n['’]t\b", r"\1 not", s)
    m=re.fullmatch(r"(.+?) did not ([a-z]+)( .*)?",s)
    if m:
        return m[1]+" "+regular_past(m[2])+(m[3] or "")
    m=re.fullmatch(r"(.+?) (does|do) not ([a-z]+)( .*)?",s)
    if m:
        verb=m[3]
        if m[2]=="does":
            if verb == "have":
                verb = "has"
            elif re.search("[^aeiou]y$",verb):
                verb=verb[:-1]+"ies"
            else:
                verb+="es" if verb.endswith(("ch","sh","s","x","z","o")) else "s"
        return m[1]+" "+verb+(m[4] or "")
    return re.sub(r"\b(is|are|was|were|will|can|has|have|had) not ",r"\1 ",s)


def quantified(s,t):
    """No vs explicit existence, or a counterexample to a universal."""
    for a,b in ((s,t),(t,s)):
        if a.startswith("not a single ") and b in ("at least one "+a[13:],"one "+a[13:]):
            return "The source and assertion disagree on whether any instance exists."
        if a.startswith("no ") and re.fullmatch(COUNT+" "+re.escape(a[3:]),b):
            return "Explicit positive count conflicts with zero for the same predicate."
        m=re.fullmatch(r"(?:at least one|one|a|an) (\w+) (?:failed to|did not) (\w+)( .*)?",a)
        if m and b=="all "+m[1]+"s "+regular_past(m[2])+(m[3] or ""):
            return "One stated exception refutes the universal claim."


def arithmetic(s,t):
    m=re.fullmatch(r"(.+) "+CHANGE+" from "+NUMBER+"% to "+NUMBER+r"%(.*)",t)
    if m:
        k=re.fullmatch(re.escape(m[1])+" "+CHANGE+" by "+NUMBER+r"(%| percentage points?)"+re.escape(m[5]),s)
        if k and Decimal(m[3])<=100 and Decimal(m[4])<=100:
            start,end=Decimal(m[3]),Decimal(m[4])
            delta=end-start
            if not delta or (delta>0)!=(m[2] in ("rose","increased","grew")):
                return
            if k[3]=="%" and not start:
                return
            expected=abs(delta) if k[3]!="%" else abs(delta)*100/start
            observed=Decimal(k[2])
            agrees=(delta>0)==(k[1] in ("rose","increased","grew"))
            yield agrees and abs(expected-observed)<=Decimal("0.5")*10**Decimal(observed.as_tuple().exponent),f"Change from {start}% to {end}% implies {expected:g}{k[3]}."
    m=re.fullmatch(r"(?:table \d+ reports that )?(\d{1,10}) (?:out )?of (\d{1,10}) (\w+) (\w+) (.+)",t)
    if m and 0<=int(m[1])<=int(m[2]) and int(m[2]):
        k=re.fullmatch(r"(?:the )?(?:percentage|proportion) of "+re.escape(m[3])+r" (\w+)ing "+re.escape(m[5])+" was "+NUMBER+"%",s)
        if k and regular_past(k[1])==m[4]:
            expected=Decimal(m[1])*100/Decimal(m[2])
            observed=Decimal(k[2])
            yield abs(expected-observed)<=Decimal("0.5")*10**Decimal(observed.as_tuple().exponent),f"Unweighted {m[1]}/{m[2]} implies {expected:g}%."
