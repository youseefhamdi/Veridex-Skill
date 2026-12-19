"""Evidence-local verification. Queue priorities are not probabilities or verdicts."""
from collections import defaultdict
from math import log2
import re
from semantic import DIRECT, ADVICE, LIMIT, FACT, ATTRIBUTED, NUMBER, NEG

from reasoning import compare
UP=re.compile(r"\b(?:increase[ds]?|higher|greater|faster|more|larger|improve[ds]?|positive)\b",re.I)
DOWN=re.compile(r"\b(?:decrease[ds]?|lower|smaller|slower|less|reduce[ds]?|negative)\b",re.I)
EDITOR=re.compile(r"\b(?:typos?|proofread\w*|grammar|grammatical|rephrase|readability|formatting|spelling|capitalization|font size|punctuation)\b",re.I)
ASSUMPTION=re.compile(r"\b(?:did not|does not|do not|cannot|never|no evidence|fail\w* to|"
                      r"lack\w*|without|ignore\w*|overlook\w*|miss\w*|omit\w*|assum\w*|"
                      r"seems? (?:like|that|to)|as far as I (?:know|understand)|"
                      r"if I understand|as I understand|my understanding|"
                      r"why (?:did|is|was|were|do|are|does)|not (?:discussed|reported|included))\b",re.I)


def signals(text,evidence):
    """Check polarity and quantities only for passages with shared context."""
    flags=[]
    q=evidence["quote"]
    if evidence["shared"]<2 or evidence["coverage"]<.22:
        return flags
    if bool(UP.search(text))!=bool(DOWN.search(text)) and bool(UP.search(q))!=bool(DOWN.search(q)):
        if bool(UP.search(text))!=bool(UP.search(q)) and not (NEG.search(text) or NEG.search(q)):
            flags.append("opposing direction")
    flags.extend(compare(text,q))
    return sorted(flags)


def candidates(index,comment):
    """Diversify the packet so a later, disputed clause can displace the opener."""
    rows=sorted(index.check(comment),key=lambda row:comment.find(row["premise"]))
    choices=[]
    pool=set()
    for row in rows:
        text=row["premise"]
        key=" ".join(text.lower().split())
        if key in pool:
            continue
        pool.add(key)
        for ev in row["evidence"]:
            ev["signals"]=signals(text,ev)
        cue=any(e["signals"] for e in row["evidence"])
        salience=(row["score"]+1.6*bool(DIRECT.search(text))+1.2*cue+
                  bool(ASSUMPTION.search(text))+.4*bool(FACT.search(text))-2*bool(EDITOR.search(text)))
        row["salience"]=round(salience,5)
        choices.append(row)
    ordered=sorted(choices,key=lambda x:-x["salience"])
    selected=ordered[:2]
    if ordered and ordered[0] is not choices[0] and choices[0] not in selected:
        selected.append(choices[0])
    for item in selected:
        item["check_all"]=True
    return selected



TECHNICAL=re.compile(r"\b(?:control|independent|baseline|comparison|validation|statistical|evidence|data|result|sample|size|method|code|analysis|assumption|statistic|significant|causal|replicate|measurement|quantitative)\w*\b",re.I)
QUALITY=re.compile(r"\b(?:sufficient|enough|detailed|exact|further|uncertain|external|important|convincing|adequat\w*|additional|robust|relevant|appropriate|alternative)\b",re.I)


def packet(index,uid,paper,text):
    return dict(uid=uid,paper=paper,packet=candidates(index,text),length=len(text.split()),
                technical=bool(TECHNICAL.search(text)))


def assess(item,row,neural,dense):
    text=item["premise"]
    ev=item["evidence"]
    overlap=max(e["coverage"] for e in ev)
    support=max(e.get("entailment",0) for e in ev) if neural else 0
    if neural and dense:
        # Long compound reviews contain many otherwise persuasive linguistic cues.
        return (2*max(e["contradiction"] for e in ev)-support
                +.5*row["technical"]+.4*overlap)
    conflict=max(e.get("contradiction",0)*e["coverage"]**.5 for e in ev) if neural else 0
    return (1.5*conflict-support+bool(ASSUMPTION.search(text))+bool(FACT.search(text))
            +bool(ATTRIBUTED.search(text))+bool(LIMIT.search(text))+overlap
            -2*bool(EDITOR.search(text))+bool(DIRECT.search(text))-1.5*bool(QUALITY.search(text))
            +.6*log2(1+row["length"]/60)+.8*row["technical"]
            +.45*any(e["signals"] for e in ev)+.3*bool(NUMBER.search(text)))


def allocate(rows,limit,neural):
    """Allocate full slots proportionally, and redistribute remainders without using outcomes."""
    if type(limit) is not int or limit<0:
        raise ValueError("Expected nonnegative review budget")
    if not rows or not limit:
        return []
    groups=defaultdict(list)
    for row in rows:
        groups[row["paper"]].append(row)
    slots=min(limit,len(rows))
    quotas={k:divmod(slots*len(g),len(rows)) for k,g in groups.items()}
    winners=set(sorted(groups,key=lambda k:(-quotas[k][1],k))[:slots-sum(x[0] for x in quotas.values())])
    selected,spare=[],[]
    for k,group in sorted(groups.items()):
        dense=sum(row["length"] for row in group)>=60*len(group)
        ordered=[]
        for row in group:
            if not row["packet"]:
                continue
            score,i=max((assess(item,row,neural,dense),i) for i,item in enumerate(row["packet"]))
            item=dict(row["packet"][i])
            item.pop("check_all",None)
            ordered.append(dict(uid=row["uid"],paper=k,risk=score,reviewed_clauses=len(row["packet"]),
                                route="long" if dense and neural else "technical",**item))
        ordered.sort(key=lambda r:(-r["risk"],r["uid"]))
        count=quotas[k][0]+int(k in winners)
        selected.extend(ordered[:count])
        spare.extend(ordered[count:])
    order=lambda r:(-r["risk"],r["uid"])
    return sorted(selected+sorted(spare,key=order)[:slots-len(selected)],key=order)
