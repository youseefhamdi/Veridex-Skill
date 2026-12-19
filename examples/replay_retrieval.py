"""Compare candidate coverage against previously saved citations, without reading labels."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"veridex"))
from retrieval import Graph


def score(documents, predicted):
    stats = {name:dict(hit=0,complete=0,matched=0,returned=0)
             for name in ("lexical_10","lexical_25","recovery_25")}
    ids = set()
    cited = total = 0
    for d in documents:
        graph = Graph(d["lines"])
        for key,text in d["comments"].items():
            if key in ids or key not in predicted:
                raise ValueError("Expected one matching prediction per comment")
            ids.add(key)
            refs = set(predicted[key]["lines"])
            if any(type(i)!=int or not 1<=i<=len(d["lines"]) for i in refs):
                raise ValueError("Invalid historical citation")
            cited += bool(refs)
            total += len(refs)
            groups = [graph.index.find(text,10), graph.index.find(text,25),
                      graph.find(text,10)+graph.find(text,10,recovery=True)]
            for group,counts in zip(groups,stats.values()):
                hits = refs.intersection(group)
                counts["hit"] += bool(hits)
                counts["complete"] += bool(refs and refs==hits)
                counts["matched"] += len(hits)
                counts["returned"] += len(set(group))
    if ids != set(predicted):
        raise ValueError("Mismatched case sets")
    return dict(comments=len(ids),with_citations=cited,citations=total,results=stats)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch",type=Path)
    parser.add_argument("historical",type=Path)
    args=parser.parse_args()
    with args.batch.open() as f:
        print(json.dumps(score(map(json.loads,f),json.loads(args.historical.read_text())["predictions"]),indent=2))
