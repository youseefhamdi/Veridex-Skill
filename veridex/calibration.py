"""Paper-disjoint calibration for independent, permitted validation records only."""
import json
import math
import sqlite3
from hashlib import sha256
from pathlib import Path


def source_id(paper):
    return sha256(paper.encode()).hexdigest()


def records(path):
    seen = set()
    with path.open() as f:
        for line in f:
            obj = json.loads(line)
            if not isinstance(obj,dict) or not all(isinstance(obj.get(k),str) and obj[k].strip()
                                                    for k in ("paper","uid")):
                raise ValueError("Each case needs a paper ID and unique case ID")
            key = (obj["paper"],obj["uid"])
            if key in seen:
                raise ValueError("Repeated case")
            seen.add(key)
            x,y = obj.get("score"),obj.get("label")
            if type(x) not in (int,float) or not math.isfinite(x) or not 0<=x<=1 or type(y)!=int or y not in (0,1):
                raise ValueError("Expected a finite score in [0,1] and a binary label")
            yield source_id(obj["paper"]),x,y


def fit(rows):
    # Pool adjacent violators after grouping ties. Each case carries equal weight.
    pool=[]
    for score,count,total in rows:
        pool.append([score,count,total])
        while len(pool)>1 and pool[-2][2]*pool[-1][1] > pool[-1][2]*pool[-2][1]:
            edge,n,y=pool.pop()
            pool[-1]=[edge,n+pool[-1][1],y+pool[-1][2]]
    return [dict(upper=x,n=n,probability=y/n) for x,n,y in pool]


def predict(model,score):
    return next((r["probability"] for r in model if score<=r["upper"]),model[-1]["probability"])


def metrics(rows,threshold):
    n=len(rows)
    tp=sum(x>=threshold and y==1 for x,y in rows)
    fp=sum(x>=threshold and y==0 for x,y in rows)
    fn=sum(x<threshold and y==1 for x,y in rows)
    def ratio(a,b):
        return a/b if b else None
    return dict(n=n,tp=tp,fp=fp,fn=fn,tn=n-tp-fp-fn,accuracy=1-(fp+fn)/n,
                precision=ratio(tp,tp+fp),recall=ratio(tp,tp+fn),f1=ratio(2*tp,2*tp+fp+fn),
                brier=sum((x-y)**2 for x,y in rows)/n)


def benchmark(data, calibration=None, threshold=.5, backend="sqlite"):
    if not 0<=threshold<=1:
        raise ValueError("Invalid threshold")
    test=list(records(data))
    if not test:
        raise ValueError("Empty test set")
    report=dict(threshold=threshold,raw=metrics([(x,y) for _,x,y in test],threshold))
    if calibration is None:
        return report
    train=list(records(calibration))
    papers={p for p,_,_ in train}
    if papers.intersection(p for p,_,_ in test):
        raise ValueError("Calibration and evaluation papers overlap")
    if {r[2] for r in train}!={0,1} or len(papers)<2:
        raise ValueError("Calibration needs both classes and at least two papers")
    if backend=="duckdb":
        try:
            import duckdb
        except ImportError as exc:
            raise ValueError("Install DuckDB or select SQLite") from exc
        db=duckdb.connect(":memory:")
    else:
        db=sqlite3.connect(":memory:")
    try:
        db.execute("create table examples (score double, label integer)")
        db.executemany("insert into examples values (?,?)",[(x,y) for _,x,y in train])
        model=fit(db.execute("select score,count(*),sum(label) from examples group by score order by score").fetchall())
    finally:
        db.close()
    report.update(calibrated=metrics([(predict(model,x),y) for _,x,y in test],threshold),
                  bins=model,calibration_papers=len(papers),backend=backend)
    return report
