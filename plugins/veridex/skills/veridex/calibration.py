"""Paper-disjoint calibration for independent, permitted validation records only."""
import json
import math
import sqlite3
from hashlib import sha256
from pathlib import Path


def source_id(paper):
    return sha256(paper.encode()).hexdigest()


def records(path,cloud_report=None):
    scores = None
    if cloud_report is not None:
        from astra_review import unique
        report=json.loads(cloud_report.read_text(encoding="utf-8"),object_pairs_hook=unique)
        if (not isinstance(report,dict) or report.get("mode")!="cloud-host" or
                report.get("confidential") is not False or not isinstance(report.get("claims"),list)):
            raise ValueError("Expected a non-confidential cloud result")
        scores={}
        for item in report["claims"]:
            if not isinstance(item,dict) or not all(isinstance(item.get(k),str) for k in ("paper","uid")):
                raise ValueError("Malformed cloud claim")
            key=(item["paper"],item["uid"])
            if key in scores:
                raise ValueError("Repeated cloud claim")
            scores[key]=item.get("uncalibrated_error_score")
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
            if scores is not None and (key not in scores or "score" in obj):
                raise ValueError("Supply matched labels only for cloud scoring")
            x,y = (scores[key] if scores is not None else obj.get("score")),obj.get("label")
            if type(x) not in (int,float) or not math.isfinite(x) or not 0<=x<=1 or type(y)!=int or y not in (0,1):
                raise ValueError("Expected a finite score in [0,1] and a binary label")
            yield (source_id(obj["paper"]),obj["uid"]),x,y
    if scores is not None and seen!=scores.keys():
        raise ValueError("Incomplete cloud labels")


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
    brier=sum((x-y)**2 for x,y in rows)/n if n else None
    return summarize(n,tp,fp,fn,brier)


def summarize(n,tp,fp,fn,brier):
    def ratio(a,b):
        return a/b if b else None
    result = dict(n=n,tp=tp,fp=fp,fn=fn,tn=n-tp-fp-fn,accuracy=ratio(n-fp-fn,n),
                fpr=ratio(fp,n-tp-fn),precision=ratio(tp,tp+fp),recall=ratio(tp,tp+fn),
                f1=ratio(2*tp,2*tp+fp+fn),brier=brier)


    targets = {"phase_1":(.72,.85,.55,.668,.10),"advanced":(.90,.95,.85,.897,.05)}
    result["targets"] = {}
    for name,limits in targets.items():
        checks = {}
        for key,limit in zip(("accuracy","precision","recall","f1","fpr"),limits):
            value = result[key]
            checks[key] = value is not None and (value<=limit if key=="fpr" else value>=limit)
        result["targets"][name] = dict(checks=checks,passed=all(checks.values()))
    return result


def benchmark(data, calibration=None, threshold=.5, backend="sqlite", baseline=None, cloud_report=None):
    if not 0<=threshold<=1:
        raise ValueError("Invalid threshold")
    test=list(records(data,cloud_report))
    if not test:
        raise ValueError("Empty test set")
    report=dict(threshold=threshold,backend=backend, threshold_rule="score >= threshold",
                threshold_ties=sum(x==threshold for _,x,_ in test))
    if cloud_report:
        report["score_definition"]="maximum uncalibrated part error score"
        claims = json.loads(cloud_report.read_text(encoding="utf-8"))["claims"]
        claims = [r for r in claims if "suggestion" in r]
        labels = {key:y for key,_,y in test}
        alerts = [(int(r["suggestion"] == "contradicted"),labels[source_id(r["paper"]),r["uid"]])
                  for r in claims if "suggestion" in r]
        if len(alerts)==len(test):
            report["suggestions"]=summarize(len(alerts),sum(x*y for x,y in alerts),
                sum(x*(1-y) for x,y in alerts),sum((1-x)*y for x,y in alerts),None)
            eligible = [a for a,r in zip(alerts,claims) if not r.get("unscored_request", r.get("gate")=="request")]
            report["unscored_requests"] = len(alerts)-len(eligible)
            report["factual_suggestions"] = (summarize(len(eligible),sum(x*y for x,y in eligible),
                sum(x*(1-y) for x,y in eligible),sum((1-x)*y for x,y in eligible),None) if eligible else None)
            report["insufficient"]=sum(r["suggestion"]=="insufficient" for r in claims)
            report["abstentions"]=sum(r.get("gate")=="host abstained" for r in claims)
            report["withheld_above_threshold"]=sum(
                r["uncalibrated_error_score"] >= threshold and r["suggestion"] != "contradicted" for r in claims)
    train=list(records(calibration)) if calibration is not None else []
    papers={p for (p,_),_,_ in train}
    if papers.intersection(p for (p,_),_,_ in test):
        raise ValueError("Calibration and evaluation papers overlap")
    if calibration is not None and ({r[2] for r in train}!={0,1} or len(papers)<2):
        raise ValueError("Calibration needs both classes and at least two papers")
    if baseline is not None:
        old={key:(x,y) for key,x,y in records(baseline)}
        if len(old)!=len(test) or any(k not in old or old[k][1]!=y for k,x,y in test):
            raise ValueError("Baseline cases or labels do not match")
        report["baseline"]=metrics(list(old.values()),threshold)
        report["changes"]={name:sum(y==label and (old[k][0]>=threshold)==prior and
                (x>=threshold)!=prior for k,x,y in test)
            for name,label,prior in (("errors_gained",1,False),("errors_lost",1,True),
                                    ("false_alerts_added",0,False),("false_alerts_removed",0,True))}
    if backend=="duckdb":
        try:
            import duckdb
        except ImportError as exc:
            raise ValueError("Install DuckDB or select SQLite") from exc
        db=duckdb.connect(":memory:")
    else:
        db=sqlite3.connect(":memory:")
    try:
        db.execute("create table evaluation (score double, label integer)")
        db.executemany("insert into evaluation values (?,?)",[(x,y) for _,x,y in test])
        summary = db.execute("""select count(*),
            count(*) filter(where score>=? and label=1),
            count(*) filter(where score>=? and label=0),
            count(*) filter(where score<? and label=1),
            avg((score-label)*(score-label)) from evaluation""",[threshold]*3).fetchone()
        report["raw"]=summarize(*summary)
        if not train:
            return report
        db.execute("create table examples (score double, label integer)")
        db.executemany("insert into examples values (?,?)",[(x,y) for _,x,y in train])
        model=fit(db.execute("select score,count(*),sum(label) from examples group by score order by score").fetchall())
    finally:
        db.close()
    report.update(calibrated=metrics([(predict(model,x),y) for _,x,y in test],threshold),
                  bins=model,calibration_papers=len(papers),backend=backend)
    return report
