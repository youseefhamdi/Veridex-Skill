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


_CONTRACTIONS = {
    "can't": "can not", "won't": "will not", "shan't": "shall not", "ain't": "is not",
    "don't": "do not", "doesn't": "does not", "didn't": "did not",
    "isn't": "is not", "aren't": "are not", "wasn't": "was not", "weren't": "were not",
    "haven't": "have not", "hasn't": "has not", "hadn't": "had not",
    "couldn't": "could not", "shouldn't": "should not", "wouldn't": "would not",
    "mustn't": "must not", "mightn't": "might not", "needn't": "need not",
}
_CONTRACTION_RE = re.compile(r"\b(?:"+"|".join(map(re.escape, _CONTRACTIONS))+r")\b")


def expand_contractions(text):
    text = text.replace("’", "'").replace("‘", "'")
    text = _CONTRACTION_RE.sub(lambda m: _CONTRACTIONS[m.group()], text)
    return re.sub(r"\bcannot\b", "can not", text)


_IRREGULAR = {
    "be":"was","begin":"began","blow":"blew","break":"broke","bring":"brought","build":"built",
    "buy":"bought","catch":"caught","choose":"chose","come":"came","cost":"cost","cut":"cut",
    "do":"did","draw":"drew","drink":"drank","drive":"drove","eat":"ate","fall":"fell",
    "feel":"felt","find":"found","fly":"flew","forget":"forgot","get":"got","give":"gave",
    "go":"went","grow":"grew","have":"had","hear":"heard","hit":"hit","hold":"held",
    "keep":"kept","know":"knew","lead":"led","leave":"left","lend":"lent","let":"let",
    "lose":"lost","make":"made","mean":"meant","meet":"met","pay":"paid","put":"put",
    "read":"read","ring":"rang","rise":"rose","run":"ran","say":"said","see":"saw",
    "sell":"sold","send":"sent","set":"set","show":"showed","sing":"sang","sink":"sank",
    "sleep":"slept","speak":"spoke","spend":"spent","stand":"stood","swim":"swam",
    "take":"took","teach":"taught","tear":"tore","tell":"told","think":"thought",
    "throw":"threw","understand":"understood","wake":"woke","wear":"wore","win":"won",
    "write":"wrote",
}


def regular_past(v):
    if v in _IRREGULAR:
        return _IRREGULAR[v]
    if v.endswith("ed"):
        return v
    if v.endswith("e"):
        return v+"d"
    if re.search("[^aeiou]y$",v):
        return v[:-1]+"ied"
    return v+"ed"


def _third_person(v):
    if v == "have":
        return "has"
    if v == "be":
        return "is"
    if v == "do":
        return "does"
    if re.search("[^aeiou]y$",v):
        return v[:-1]+"ies"
    if v.endswith(("ch","sh","s","x","z","o")):
        return v+"es"
    return v+"s"


def _singular_subject(prefix):
    last = prefix.split()[-1] if prefix.split() else ""
    if last in ("he","she","it","this","that"):
        return True
    if last in ("we","they","you","i","these","those") or last.endswith("s"):
        return False
    return True


def negatives(s):
    s = expand_contractions(s)
    m=re.fullmatch(r"(.+?) did not ([a-z]+)( .*)?",s)
    if m:
        return m[1]+" "+regular_past(m[2])+(m[3] or "")
    m=re.fullmatch(r"(.+?) (does|do) not ([a-z]+)( .*)?",s)
    if m:
        verb=m[3]
        if m[2]=="does":
            verb=_third_person(verb)
        return m[1]+" "+verb+(m[4] or "")
    m=re.fullmatch(r"(.+?) (can|could|will|would|should|must|may|might) not ([a-z]+)( .*)?",s)
    if m:
        verb=m[3]
        if _singular_subject(m[1]):
            verb=_third_person(verb)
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
