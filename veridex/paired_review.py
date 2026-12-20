"""Two separate evidence views, source-bound adjudication and conservative calibration."""
import json
from collections import defaultdict
from pathlib import Path
from hashlib import sha256
import counter_review
import recovery
from cloud_batch import decode, adjudicate
from calibration import fit

def groups(docs):
    group=[]
    size=n=0
    for d in docs.values():
        cost=len(json.dumps(d,ensure_ascii=False))+len(d["lines"])*8
        if group and (size+cost>228000 or n+len(d["comments"])>30):
            yield group
            group=[]
            size=n=0
        group.append(d)
        size+=cost
        n+=len(d["comments"])
    if group:
        yield group

def split_docs(docs):
    groups=[]; group=[]; count=0
    for doc in docs.values():
        items=list(doc["comments"].items())
        while items:
            take=items[:24-count]
            group.append(dict(doc,comments=dict(take)))
            count+=len(take)
            items=items[len(take):]
            if count==24:
                groups.append(group)
                group=[];count=0
    if group:groups.append(group)
    return groups


def views(docs):
    papers={d["paper"]:d for d in docs}
    if len(papers)!=len(docs) or not docs:
        raise ValueError("Nonempty input with unique paper IDs required")
    return {"recovery":(recovery,groups(papers)), "counter":(counter_review,split_docs(papers))}


def packets(docs):
    return {k:dict(instruction=module.PROMPT,schema=module.schema(),
                   packets=[module.make_batch(group) for group in batches])
            for k,(module,batches) in views(docs).items()}


def collect(module,batches,replies,unavailable=None):
    if not isinstance(replies,list):
        raise ValueError("Expected an array of batch replies")
    pending={}
    for reply in replies:
        if not isinstance(reply,dict) or not isinstance(reply.get("batch"),str) or reply["batch"] in pending:
            raise ValueError("Invalid or repeated batch")
        pending[reply["batch"]]=reply
    rows={}
    for group in batches:
        packet=module.make_batch(group)
        reply=pending.pop(packet["batch"],None)
        if reply is None:
            raise ValueError("Missing or stale review batch")
        if set(reply)=={"batch","unavailable"} and reply["unavailable"]=="provider refusal" and unavailable is not None:
            for paper in packet["papers"]:
                for item in paper["reviews"]:
                    unavailable.add(item["id"])
            continue
        answers=module.validate(packet,reply)
        for r in reply["rows"]:
            uid=r["id"]
            if uid in rows:
                raise ValueError("Repeated comment")
            rows[uid]=(answers[uid],r)
    if pending:
        raise ValueError("Unexpected batches")
    return rows


def combine(a,b):
    """Choose evidence, preserving refusal and unresolved conflicts separately."""
    x,y=a["false_percent"]/100,b["false_percent"]/100
    if a["label"]==b["label"]:
        return int(y>x) if a["label"]=="F" else int(y<x),(x+y)/2,"agreement"
    if "U" in (a["label"],b["label"]):
        index=int(a["label"]=="U")
        return index,.5+.8*((x,y)[index]-.5),"single reader"
    # Opposing verdicts may be about different clauses. Require direct evidence
    # to overturn a positive reading of the same premise.
    index=int(b["label"]=="F")
    if a["clause"]!=b["clause"]:
        return index,.5+.8*(max(x,y)-.5),"different premises"
    return index,(x+y)/2,"conflict"


def fingerprint(doc):
    return sha256(" ".join(" ".join(doc["lines"]).lower().split()).encode()).hexdigest()


def reliability(samples):
    """Shrink each observed bin towards its mean forecast with 20 prior cases."""
    bins=defaultdict(list)
    for probability,label in samples:
        if not 0<=probability<=1 or type(label)!=int or label not in (0,1):
            raise ValueError("Invalid calibration observation")
        if probability!=.5:
            bins[min(9,int(probability*10))].append((probability,label))
    table=[]
    for i,items in sorted(bins.items()):
        n=len(items)
        if n<5:
            continue
        mean=sum(p for p,_ in items)/n
        table.append((mean,n+20,sum(y for _,y in items)+20*mean))
    if not table or table[0][0]>=.5 or table[-1][0]<=.5:
        raise ValueError("Insufficient independent calibration support")
    return fit(table)


def adjust(p,curve):
    # Interpolate, preserving the midpoint for abstentions and avoiding extrapolation.
    if p==.5:
        return p
    # The development set has only twenty independent study families.
    # Two neutral pseudo-observations per class limit transfer confidence.
    if not 0<=p<=1:
        raise ValueError("Invalid forecast")
    if p in (0,1):
        return (20*p+2)/24
    knots=[(0.,0.),(.5,.5),(1.,1.)]
    for point in curve:
        x,y=point["upper"],point["probability"]
        if not 0<=x<=1 or not 0<=y<=1:
            raise ValueError("Invalid calibration curve")
        if 0<x<1 and (x-.5)*(y-.5)>0:
            knots.append((x,y))
    knots.sort()
    for (x,a),(z,b) in zip(knots,knots[1:]):
        if x<p<=z:
            return (20*(a+(p-x)*(b-a)/(z-x))+2)/24
    raise ValueError("Invalid forecast")


def decide(docs,readers,profile,unavailable=None):
    if any(fingerprint(d) in profile["sources"] for d in docs):
        raise ValueError("Calibration paper overlap")
    first,second=readers
    unavailable=unavailable or (set(),set())
    if unavailable[0] & unavailable[1]:
        raise ValueError("No valid reading for one or more cases")
    if (first.keys()|unavailable[0])!=(second.keys()|unavailable[1]):
        raise ValueError("Incomplete independent readings")
    answers,scores,meta={},{},{}
    for uid in first.keys()|second.keys():
        if uid not in first or uid not in second:
            answer,r=first.get(uid) or second[uid]
            raw=.5+.8*(r["false_percent"]/100-.5)
            probability=adjust(raw,profile["curve"])
            withheld=r["label"]=="F" and probability<.65
            answers[uid]=dict(answer,label="U") if withheld else answer
            scores[uid]=raw
            meta[uid]=dict(status="provider refusal",withheld=withheld,probability=probability,
                           recovery=r if uid in first else None,counter=r if uid in second else None)
            continue
        pair=first[uid],second[uid]
        a,b=pair[0][1],pair[1][1]
        choice,raw,status=combine(a,b)
        probability=adjust(raw,profile["curve"])
        chosen=pair[choice][0].copy()
        withheld=status=="conflict" or (chosen["label"]=="F" and probability<.65)
        if withheld:
            chosen.update(label="U",reason="Conflicting readings or low confidence. Verify cited evidence.")
        answers[uid]=chosen
        scores[uid]=raw
        meta[uid]=dict(status=status,withheld=withheld,probability=probability,
                       recovery=a,counter=b)
    result=adjudicate(docs,answers,scores)
    result.update(mode="codex-paired",calibration=profile["description"])
    for row in result["claims"]:
        detail=meta[row["uid"]]
        row["paired"]=detail
        if detail["withheld"]:
            row["gate"]="counter-review withheld"
    return result


def review(docs,path):
    from astra_review import plan
    plan(docs)
    if path is None:
        return packets(docs)
    replies=decode(path.read_text(encoding="utf-8"))
    if not isinstance(replies,dict) or set(replies)!={"counter","recovery"}:
        raise ValueError("Expected separate recovery and counter responses")
    unavailable=[set(),set()]
    readers=[collect(module,batches,replies[k],unavailable[i])
             for i,(k,(module,batches)) in enumerate(views(docs).items())]
    if hasattr(__loader__,"get_data") and hasattr(__loader__,"archive"):
        raw=__loader__.get_data(str(Path(__file__).with_name("paired_curve.json"))).decode()
    else:
        raw=Path(__file__).with_name("paired_curve.json").read_text()
    return decide(docs,readers,decode(raw),unavailable)
