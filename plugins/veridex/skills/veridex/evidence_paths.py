"""Paper-local candidate relations. A path is a reading aid, never a proof."""
import re
import sqlite3
from collections import defaultdict
from contextlib import closing

from scientific import execute

FACT = re.compile(r"\b(?:we (?:find|show|demonstrate|observe|hypothesize)|hypothesis|claim|outperforms?|improves?|achieves?)\b", re.I)
CI = re.compile(r"\b(?:confidence intervals?|CI)\b", re.I)
TABLE = re.compile(r"^\s*#*\s*table\s+([a-z]?\d+|[ivxlcdm]+)\b", re.I)


def relations(graph, rust=None):
    """Build explicit links and bounded same-block candidates with provenance."""
    nodes = defaultdict(set)
    for kind, ids in graph.entities.items():
        for i in ids:
            nodes[i].add({"data":"dataset"}.get(kind,kind))
    for i in graph.ids:
        line = graph.lines[i-1]
        for kind, pattern in (("claim",FACT),("table",TABLE),("confidence_interval",CI)):
            if pattern.search(line):
                nodes[i].add(kind)
    edges = set()
    def link(i, j, reason):
        for src, dst in (("claim","experiment"),("experiment","dataset"),
                         ("experiment","baseline"),("experiment","table"),
                         ("table","metric"),("metric","confidence_interval"),
                         ("claim","limitation")):
            if src in nodes[i] and dst in nodes[j]:
                edges.add((i,src,j,dst,reason))
    for i in sorted(nodes):
        link(i,i,"same line")
        for j, kind in graph.edges.get(i,{}).items():
            if kind in ("reference","caption context"):
                link(i,j,kind)
        for j in range(i+1,min(i+4,len(graph.lines)+1)):
            if j not in graph.bags or not graph.lines[j-1].strip() or graph.sections.get(i)!=graph.sections.get(j):
                break
            if nodes[j] & {"table","experiment","claim"}:
                if "experiment" in nodes[j] and "claim" in nodes[i]:
                    edges.add((i,"claim",j,"experiment","nearby"))
                if "table" in nodes[j] and "experiment" in nodes[i]:
                    edges.add((i,"experiment",j,"table","nearby"))
                break
            if "metric" in nodes[j] and "metric" in nodes[i]:
                break
            link(i,j,"nearby")
    for ref in graph.citations:
        if ref["status"]=="linked" and "claim" in nodes[ref["line"]]:
            edges.add((ref["line"],"claim",ref["entries"][0],"citation","support unverified"))
    # Use compact typed IDs for both backends. Do not pass manuscript text to SQL or Rust.
    keys = sorted({x for i,a,j,b,_ in edges for x in ((i,a),(j,b))})
    index = {k:n for n,k in enumerate(keys)}
    pairs = sorted({(index[i,a],index[j,b]) for i,a,j,b,_ in edges})
    if rust:
        rows = execute([str(rust.resolve()),"--paths"],[" ".join(f"{a}:{b}" for a,b in pairs)]) if pairs else []
        paths = [tuple(map(int,p.split(":"))) for row in rows for p in row.split()]
        allowed = set(pairs)
        if any(len(p)!=3 or p[:2] not in allowed or p[1:] not in allowed for p in paths):
            raise ValueError("Invalid Rust graph path")
    else:
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("create table edge (a integer,b integer, primary key(a,b))")
            db.executemany("insert into edge values (?,?)",pairs)
            paths = db.execute("select x.a,x.b,y.b from edge x join edge y on x.b=y.a order by 1,2,3").fetchall()
    return dict(edges=[dict(source=[i,a],target=[j,b],basis=r) for i,a,j,b,r in sorted(edges)],
                paths=[[list(keys[n]) for n in path] for path in paths])


def citation_checks(graph, supplied, nli):
    if not isinstance(supplied,dict) or any(not isinstance(k,str) or not k.isdigit() or
            not isinstance(v,str) or not v.strip() for k,v in supplied.items()):
        raise ValueError("Expected numbered citation excerpts")
    checks = []
    for ref in graph.citations:
        excerpt = supplied.get(ref["number"])
        item = dict(ref,support="unverified")
        if ref["status"]=="linked" and excerpt:
            item.update(excerpt=excerpt,support="inspect context")
            if nli:
                item["nli"] = nli.score([(excerpt,graph.lines[ref["line"]-1])])[0]
        checks.append(item)
    return checks


def table_context(graph, ids):
    """Extra numerical blocks under a retrieved caption, kept outside ranked hits."""
    seen = set(ids)
    context = []
    for i in ids:
        if not TABLE.match(graph.lines[i-1]):
            continue
        for j in range(i+1,min(i+17,len(graph.lines)+1)):
            text = graph.lines[j-1]
            if (j not in graph.bags or not text.strip() or len(text)>240 or TABLE.match(text)
                    or re.match(r"^(?:#|fig(?:ure)?\.?\s+\w|references\b|appendix\b)",text,re.I)):
                break
            if j not in seen and re.search(r"\d\s*%|\d\s*/\s*\d|\d+\.\d+|\b\d+\s+\d+\b",text):
                context.append(dict(caption=i,line=j,quote=text))
                seen.add(j)
                if len(context)==12:
                    return context
    return context


def source_uses(dossiers):
    """Group reused artifacts by digest, without inferring independence from different names."""
    links=defaultdict(list)
    for claim,data in dossiers.items():
        for name,identity in data.get("files",{}).items():
            links[identity].append(dict(claim=claim,file=name))
    return [{"digest":key,"uses":uses} for key,uses in sorted(links.items()) if len(uses)>1]
