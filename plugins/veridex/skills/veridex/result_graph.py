"""Recover outcome/arm dependencies and check scoped numerical subclaims.

No label, gold rationale or model score enters this module. An arithmetic witness
covers the calculation only. It cannot validate an interpretation of the study.
"""
import re
from fractions import Fraction
from symbolic import relation

OUTCOME = re.compile(r"^outcome measurement\s*:\s*$",re.I)
ARM = re.compile(r"^results\s+(\d+)\s*:\s*$",re.I)
VALUE = re.compile(r"^unit of measure:\s*(.+?)\s{2,}([+−-]?(?:\d[\d,]*(?:\.\d+)?|\.\d+))(?=\s|$)",re.I)
TOTAL = re.compile(r"^overall number of participants analy[sz]ed:\s*([\d,]+)$",re.I)
STAT = re.compile(r"^(?:measure type:|mean\b|median\b|geometric mean\b|least squares mean\b)",re.I)
NUM = r"[+−-]?(?:\d{1,12}(?:\.\d{1,10})?|\.\d{1,10})"
RATIO = re.compile(rf"({NUM})/({NUM})\*100(>=|<=|>|<|==|=)({NUM})")
DELTA = re.compile(rf"({NUM})-\(?({NUM})\)?(>=|<=|>|<|==|=)({NUM})")


def blocks(lines):
    """Partition at outcome and arm boundaries, retaining exact line identity."""
    sections=[]
    section=arm=None
    for i,raw in enumerate(lines,1):
        t=raw.strip()
        if OUTCOME.fullmatch(t):
            section=dict(header=[i],arms=[])
            sections.append(section)
            arm=None
        elif not t or section is None:
            continue
        elif ARM.fullmatch(t):
            arm=dict(header=[i],values=[],totals=[],stat=[],exposure=[])
            section["arms"].append(arm)
        elif arm is None:
            section["header"].append(i)
        elif t.lower().startswith("arm/group title:"):
            arm["header"].append(i)
        elif TOTAL.fullmatch(t):
            arm["totals"].append(i)
        elif STAT.match(t):
            arm["stat"].append(i)
        elif t.lower().startswith("unit of measure:"):
            arm["values"].append(i)
        elif not arm["totals"] and not arm["values"] and (
                t.lower().startswith("arm/group description:") or arm["exposure"]):
            arm["exposure"].append(i)
    return sections


def dependencies(lines,ids):
    """Only expand a cited measurement, denominator or statistic. Never add other arms."""
    selected=set(ids)
    links=[]
    for section in blocks(lines):
        for arm in section["arms"]:
            data=arm["values"]+arm["totals"]+arm["stat"]
            hits=sorted(set(data)&set(ids))
            if not hits:
                continue
            context=section["header"]+arm["header"]+arm["totals"]+arm["stat"]
            # Preserve the intervention, including dose or schedule continuation
            # lines. Same outcome labels can refer to different exposures.
            context+=arm["exposure"][:6]
            if len(arm["values"])==1:
                context+=arm["values"]
            links.append(dict(seeds=hits,context=sorted(set(context)-set(ids))))
            selected.update(context)
    return sorted(selected),links


def number(t):
    return Fraction(t.replace("−","-").replace(",",""))


def witness(lines,ids,expression,claim):
    """Identify a unique source binding for a rate or a same-statistic arm contrast."""
    def ungroup(value):
        return re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))", "", value)
    lines = [ungroup(line) for line in lines]
    claim = ungroup(claim)
    s=ungroup(expression).replace(" ","").replace("−","-")
    ratio,delta=RATIO.fullmatch(s),DELTA.fullmatch(s)
    bound=re.fullmatch(rf"({NUM})(>=|<=|>|<|==|=)({NUM})",s)
    if not (ratio or delta or bound):
        return
    m=ratio or delta or bound
    if not relation(s,claim,[lines[i-1] for i in ids]):
        return
    x,y=number(m[1]),number(m[3] if bound else m[2])
    solutions=[]
    for section in blocks(lines):
        rows=[]
        for arm in section["arms"]:
            if len(arm["values"])!=1 or len(arm["header"])!=2 or len(arm["stat"])!=1:
                continue
            i=arm["values"][0]
            if i not in ids:
                continue
            v=VALUE.match(lines[i-1].strip())
            if not v or not re.fullmatch(NUM,v[2]):
                continue
            from unit_notation import canonical_unit
            unit=canonical_unit(v[1])
            if unit.casefold() in {"participants", "patients", "subjects", "percent", "percentage points"}:
                unit = unit.casefold()
            stat=lines[arm["stat"][0]-1].casefold().strip()
            rows.append((number(v[2]),unit,stat,i,arm))
        for a,u,k,i,arm in rows:
            if a!=x:
                continue
            if bound:
                # A comparison threshold must come from the claim or a
                # conventional zero/majority boundary. A second measured
                # value needs a compatible statistic in the same outcome.
                counterpart=[j for b,v,h,j,_ in rows if b==y and i!=j and u==v and k==h]
                if len(counterpart)==1:
                    solutions.append(("same-outcome comparison",i,counterpart[0],u))
                elif not counterpart and (y==0 or
                       (y==50 and "percent" in u and re.search(r"\b(?:majority|most|half)\b",claim,re.I)) or
                       any(number(t)==y for t in re.findall(r"(?<![.\w])"+NUM+r"(?![.\d])",claim))):
                    solutions.append(("measurement versus threshold",i,None,u))
            elif ratio:
                if u not in ("participants","patients","subjects") or len(arm["totals"])!=1 or not 0<=x<=y or y<=0:
                    continue
                j=arm["totals"][0]
                if j in ids and number(TOTAL.fullmatch(lines[j-1].strip())[1])==y:
                    solutions.append(("count / analyzed × 100",i,j,u))
            elif delta:
                for b,v,h,j,_ in rows:
                    if i!=j and y==b and u==v and k==h:
                        solutions.append(("between-arm difference",i,j,u))
    if len(solutions)==1:
        kind,i,j,u=solutions[0]
        return dict(kind=kind,operands=[dict(line=i,value=str(x)),dict(line=j,value=str(y),role="source" if j else "threshold")],
                    unit=u,expression=expression,scope="calculation only")


def bundle(lines,ids,reason,claim):
    expanded,links=dependencies(lines,ids)
    try:
        proof=witness(lines,expanded,reason,claim) if links else None
    except (ValueError,ArithmeticError):
        proof=None
    return dict(links=links,calculation=proof,
                evidence=[dict(line=i,quote=lines[i-1]) for i in expanded])


def panel_claims(dossiers):
    """Return every declared claim per panel, even if their scientific judgments differ."""
    result={}
    for claim,data in dossiers.items():
        for row in data["record"].get("figures",[]):
            key=(row["page"],row["label"],row.get("panel",""))
            result.setdefault(key,{})[claim]=row.get("support","unassessed")
    return [dict(page=k[0],label=k[1],panel=k[2],claims=v) for k,v in result.items()]
