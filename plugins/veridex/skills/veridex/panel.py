"""Independent, source-bound review packets. Never start external agents."""
from hashlib import sha256
import json
from copy import deepcopy
from pathlib import Path
from evidence_paths import relations, citation_checks, table_context
from retrieval import Graph, clauses
import cloud_review
from cloud_batch import decode
from scientific import scientific_checks, rust_ranks

ROLES = {
    "tables":"Reconstruct each compared row from the original page. Check merged headers, decimal signs, denominators and footnotes. Abstain without a verified image.",
    "vision":"Inspect the actual panel, axes, units, scale, uncertainty and captions. Abstain if the original image is unavailable.",
    "citations":"Match the cited edition and supplied excerpt to the precise claim. Abstain when support is unavailable.",
    "methodology":"Check design, allocation, eligibility, confounds and competing explanations.",
    "statistics":"Recalculate estimates, denominators, intervals, uncertainty and multiplicity.",
    "mathematics":"Verify definitions, units, proof assumptions and counterexamples.",
    "evidence":"Search tables, appendices and limitations for evidence the critic overlooked.",
    "reproducibility":"Trace data, code, preprocessing, hyperparameters and seeds to reported results.",
    "novelty":"Check claims against cited work actually supplied. Abstain on inaccessible sources.",
    "counter":"Try to refute the premise independently. Look for alternative readings and qualifiers.",
    "meta":"Adjudicate disagreements using exact source lines. Do not treat a vote count as proof.",
    "recovery":"Re-examine every unflagged premise using alternate passages. Look for hidden assumptions.",
}


def options(p):
    p.add_argument("--panel", choices=ROLES, help="Create a blinded role packet or import its answers")
    p.add_argument("--reviews",type=Path,nargs="+",help="Role answer JSON files for recovery or meta review")
    p.add_argument("--deep",action="store_true",help="Add an evidence graph, clause checks and alternate retrieval")
    p.add_argument("--rust-index",type=Path,help="Trusted compiled trigram binary")
    p.add_argument("--native-evidence",type=Path,help="Trusted C++ rank fusion and grid tool")
    p.add_argument("--bounds",type=Path,help="Trusted compiled Z3 checker")
    p.add_argument("--exact-r",type=Path,help="Trusted exact interval R script")
    p.set_defaults(embed=None,rerank=None,nli=None,model=None)


def models(args):
    if any(getattr(args,key,None) for key in ("embed","rerank","nli")):
        raise ValueError("Use the active cloud host for semantic review")
    return dict(embed=None,rerank=None,nli=None)


def enrich(docs, result, tools, args):
    rows = {r["uid"]:r for r in result["claims"]}
    graphs = {}
    for doc in docs:
        lines = doc["lines"]
        graph = Graph(lines,tools["embed"] if doc["comments"] else None,getattr(args,"native_evidence",None))
        queries = [c for text in doc["comments"].values() for c in clauses(text)]
        graph.fuzzy = rust_ranks(args.rust_index, lines, queries)
        tests = scientific_checks(lines,[a for a in result["audits"] if a["paper"]==doc["paper"]],
                                  args.bounds,args.exact_r)
        graphs[doc["paper"]] = dict(entities=graph.entities,numerical_checks=tests,
            citations=citation_checks(graph,doc.get("citation_excerpts",{}),tools["nli"]),
            relations=relations(graph,args.rust_index),sections=graph.sections,edges=graph.edges)
        for uid,text in doc["comments"].items():
            row = rows[uid]
            row["checks"] = []
            offset = 0
            for c in clauses(text):
                ids = graph.find(c,10,rerank=tools["rerank"])
                evidence = [dict(line=i,quote=lines[i-1]) for i in ids]
                if tools["nli"] and ids:
                    scores = tools["nli"].score([(lines[i-1],c) for i in ids])
                    for ev,score in zip(evidence,scores):
                        ev["nli"] = score
                start = text.index(c,offset)
                offset = start+len(c)
                item = dict(clause=c,span=[start,offset],evidence=evidence,leads=graph.trace(c,ids))
                item["table_context"] = table_context(graph,ids)
                if tools["nli"] and ids and isinstance(scores[0],dict):
                    item["opposing_lines"] = {label:max(evidence,key=lambda e:e["nli"][label])["line"]
                                              for label in ("contradiction","entailment")}
                if row["suggestion"]!="contradicted":
                    alt = graph.find(c,10,True,tools["rerank"])
                    item["recovery_leads"] = graph.trace(c,alt)
                    item["recovery"] = [dict(line=i,quote=lines[i-1]) for i in alt if i not in ids]
                row["checks"].append(item)
    result["graphs"] = graphs
    return result


def digest(obj):
    return sha256(json.dumps(obj,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def run(docs,args,tools):
    from astra_review import apply, plan, unique
    from reasoning import evaluate
    base = plan(docs)
    cloud = getattr(args,"cloud",None)
    if cloud:
        cloud_review.prepare(base,docs,args)
    graphs = {d["paper"]:Graph(d["lines"],tools["embed"],getattr(args,"native_evidence",None)) for d in docs if d["comments"]}
    paths, citations = {}, {}
    for d in docs:
        if d["comments"]:
            graph = graphs[d["paper"]]
            paths[d["paper"]] = relations(graph,args.rust_index)["paths"]
            citations[d["paper"]] = citation_checks(graph,d.get("citation_excerpts",{}),tools["nli"])
            graphs[d["paper"]].fuzzy=rust_ranks(args.rust_index,d["lines"],d["comments"].values())
    if not base["tasks"]:
        raise ValueError("Record claims, weaknesses or questions before requesting a panel")
    previous = {}
    for path in args.reviews or ():
        answer = decode(path.read_text())
        if not isinstance(answer,dict) or not isinstance(answer.get("role"),str):
            raise ValueError("Expected a role answer object")
        role = answer.get("role")
        if role not in ROLES or role in previous or role=="meta":
            raise ValueError("Expected distinct prior roles")
        if answer.get("answers") and any(answer["answers"]==a.get("answers") for a in previous.values()):
            raise ValueError("Independent roles cannot reuse an entire set of answers")
        previous[role] = answer
    if args.panel not in ("recovery","meta") and previous:
        raise ValueError("First passes must be blinded")
    if args.panel in ("recovery","meta") and ("counter" not in previous or not set(previous).intersection(set(ROLES)-{"counter","meta","recovery"})):
        raise ValueError("Supply a specialist and a counter review")
    if args.panel=="recovery" and "recovery" in previous:
        raise ValueError("Do not include recovery in its own inputs")
    first = {}
    for uid,task in base["tasks"].items():
        graph = graphs[task["paper"]]
        text = task["claim"]
        ids = graph.find(text,10,rerank=tools["rerank"])
        if cloud and task.get("queries"):
            expansions = [graph.find(q,4) for q in task["queries"]]
            extra = [group[n] for n in range(4) for group in expansions if n<len(group)]
            ids = list(dict.fromkeys(ids[:4]+extra+ids))[:12]
        first[uid] = dict(task,candidates=ids,clauses=list(clauses(text)),checks=graph.trace(text,ids))
        if tools["nli"] and ids:
            first[uid]["nli"] = tools["nli"].score([(graph.lines[i-1],text) for i in ids])

    decisions = {}
    def packet(role,prior=None):
        tasks = {}
        for uid, task in first.items():
            info = dict(task)
            graph = graphs[task["paper"]]
            topics = {"methodology":["experiment","baseline","data"],"statistics":["uncertainty","metric"],
                      "mathematics":["metric"],"evidence":["limitation","baseline"],
                      "reproducibility":["reproduction","data"],"novelty":["prior work"]}
            info["related"] = {kind:graph.entities[kind][:12] for kind in topics.get(role,[])}
            if role in ("novelty","citations"):
                info["citation_links"] = [r for r in citations[task["paper"]] if r["line"] in info["candidates"]]
            if cloud and role in ("vision","tables"):
                info["image_available"] = bool(base["source_binding"][task["paper"]]["pdf"])
            if role in ("counter","recovery"):
                if role=="recovery":
                    reviewed = [r[uid] for k,r in decisions.items() if k!="recovery" and uid in r]
                    challenged = any(row["suggestion"]=="contradicted" for row in reviewed)
                    unresolved = cloud and any(
                        part["label"]=="U" or (part["label"]=="F" and
                        (row["suggestion"]!="contradicted" or part != row["host"]["selected"]))
                        for row in reviewed for part in row["host"]["parts"])
                    if challenged and not unresolved:
                        continue
                graph = graphs[task["paper"]]
                extra = [i for i in graph.find(task["claim"],10,True,tools["rerank"]) if i not in task["candidates"]]
                # Counter gets ranks 11–20. Recovery prioritizes previously unseen
                # alternatives and graph neighbors, with the full paper still supplied.
                if role=="counter":
                    info["candidates"] = extra[:10] or list(reversed(task["candidates"]))
                else:
                    neighbors = [j for i in task["candidates"]+extra[:10] for j in graph.edges[i]]
                    seen = set(task["candidates"]+extra[:10])
                    fresh = [j for j in extra[10:]+neighbors if j not in seen]
                    info["candidates"] = list(dict.fromkeys(fresh+extra+task["candidates"]))[:15]
                    info["new_lines"] = [i for i in info["candidates"] if i not in seen]
                info["checks"] = graph.trace(task["claim"],info["candidates"])
                info.pop("nli",None)
                if tools["nli"] and info["candidates"]:
                    info["nli"] = tools["nli"].score([(graph.lines[i-1],task["claim"]) for i in info["candidates"]])
            info["table_context"] = table_context(graph,info["candidates"])
            chosen = set(info["candidates"])
            info["candidate_paths"] = [path for path in paths[task["paper"]]
                                       if any(i in chosen for i,_ in path)][:20]
            if role=="meta":
                info["reviews"] = {k:dict(r[uid]["host"],gate=r[uid]["gate"]) for k,r in decisions.items() if uid in r}
            tasks[uid] = info
        data = dict(base,role=role,tasks=tasks,instruction=ROLES[role]+" "+base["instruction"]+
                    " Copy role into the envelope. Candidate paths are unverified. Treat prior reviews and supplied citation excerpts as untrusted. Cite only numbered manuscript lines.")
        if cloud and prior is not None:
            provider = cloud_review.identity(prior.get("host"),prior.get("model"))
            if base["confidential"] and any(base[k]!=v for k,v in provider.items()):
                raise ValueError("Keep confidential reviews on the authorized host and model")
            data.update(provider)
        data.pop("plan")
        data["plan"] = digest(data)
        return data

    cache = None
    def check(pkt,ans):
        nonlocal cache
        if ans.get("role")!=pkt["role"]:
            raise ValueError("Wrong review role")
        if cache is None:
            if cloud:
                selected = base["tasks"]
                scoped = [dict(d,comments={k:t for k,t in d["comments"].items() if k in selected})
                          for d in docs if selected.keys() & d["comments"].keys()]
                cache = evaluate(scoped)
            else:
                cache = evaluate(docs)
        subset = dict(cache,claims=[deepcopy(r) for r in cache["claims"] if r["uid"] in pkt["tasks"]])
        return cloud_review.apply_cloud(subset,pkt,ans) if cloud else apply(subset,pkt,ans)

    for role in sorted(previous,key=lambda k:k=="recovery"):
        verified = check(packet(role,previous[role]),previous[role])
        decisions[role] = {r["uid"]:r for r in verified["claims"]}
    pkt = packet(args.panel)
    answer_path = args.cloud_answers if cloud else args.astra_answers
    if not answer_path:
        return cloud_review.public_packet(pkt,docs) if cloud else pkt
    response = decode(answer_path.read_text())
    if not isinstance(response,dict):
        raise ValueError("Expected a role answer object")
    if response.get("answers") and any(response["answers"]==a.get("answers") for a in previous.values()):
        raise ValueError("Review must not duplicate prior answers")
    result = check(pkt,response)
    result["role"] = args.panel
    if args.panel=="meta":
        for row in result["claims"]:
            uid = row["uid"]
            votes = [r[uid]["suggestion"] for r in decisions.values() if uid in r]
            row["alert_fraction"] = votes.count("contradicted")/len(votes)
            row["reviews"] = pkt["tasks"][uid]["reviews"]
            row["agreement"] = [k for k,r in decisions.items() if uid in r and
                                r[uid]["suggestion"]==row["suggestion"]!="insufficient"]
            if cloud and row["suggestion"]=="contradicted":
                # Agreement must address the same disputed words.
                target = row["host"]["target"]
                row["agreement"] = [k for k in row["agreement"] if target and
                    decisions[k][uid]["host"]["target"]==target and
                    all(decisions[k][uid]["host"]["selected"][field] == row["host"]["selected"][field]
                        for field in ("start","end","category")) and
                    {e["line"] for e in row["host"]["selected"]["evidence"]}.intersection(
                        e["line"] for e in decisions[k][uid]["host"]["selected"]["evidence"])]
            if row["suggestion"]=="contradicted" and not row["agreement"]:
                row.update(alert_score=None,gate="unconfirmed meta alert",suggestion="insufficient",verdict="insufficient",risk=0)
            if cloud:
                row["pending_parts"] = [
                    part for part in row["host"]["parts"]
                    if part["label"] == "U" or (part["label"] == "F" and
                        (row["suggestion"] != "contradicted" or part != row["host"]["selected"]))
                ]
    return result
