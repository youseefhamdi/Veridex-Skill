"""Local, per-claim evidence maps. Never execute supplied artifacts."""
from hashlib import sha256
import json
from pathlib import Path

from fractions import Fraction
from science import text, number, numeric_tokens

OBLIGATIONS = {
    "method": "Isolate component credit with a matched ablation. Check losing baselines.",
    "dataset": "Check sampling, duplicate families, provenance and split leakage.",
    "theory": "Check quantifiers, boundary cases, assumptions and the first unsupported step.",
    "measurement": "Check calibration, aggregation, uncertainty and denominators.",
    "replication": "Compare versions, protocols, environments and deviation explanations.",
    "survey": "Check inclusion rules, exclusions, cutoff date and contrary studies.",
    "system": "Check workloads, hardware, resources, variability and failure cases.",
    "empirical": "Check population, confounding, competing explanations and subgroup reversals.",
}
ROLES = {
    "plot": "Read ticks, direction, scale, legend, uncertainty and sample sizes.",
    "table": "Match multi-level headers, footnotes, units, best values and missing cells.",
    "pipeline": "Trace input to output and check split boundaries and stage order.",
    "architecture": "Check shapes, arrows and component names against the method.",
    "concept": "Check the analogy and its limits. A schematic cannot prove a measured gain.",
    "taxonomy": "Check category overlap, omissions and examples.",
    "image": "Compare scale bars, crops, controls and panel labels.",
}


def local(root, name):
    path = root / name
    if (Path(name).name != name or path.is_symlink() or not path.is_file()
            or path.resolve().parent != root.resolve() or path.stat().st_nlink != 1 or path.stat().st_size > 32 * 1024**2):
        raise ValueError("Use a local regular session file up to 32 MiB")
    return path.read_bytes()


def rows(record, key):
    items = record.get(key, [])
    if not isinstance(items, list) or not all(isinstance(r, dict) for r in items):
        raise ValueError(f"Expected a list of objects for {key}")
    return items


def anchor(row, lines):
    from audit import quoted_span
    if type(row.get("line")) is not int:
        raise ValueError("Supply an integer source line")
    quoted_span(lines, row["line"], text(row, "quote"))


def disagreements(sections):
    """Intersect displayed rounding intervals only for explicitly aligned measurements."""
    bounds = {}
    for row in sections:
        if "measure" not in row and "value" not in row:
            continue
        key = text(row,"measure")
        value = number(text(row,"value"))
        if "quote" in row and not any(value == token and value.same_quantum(token)
                                     for token in numeric_tokens(row["quote"])):
            raise ValueError("Supply the displayed value and precision from the section quote")
        half = Fraction(10) ** value.as_tuple().exponent / 2
        lo, hi = Fraction(value)-half, Fraction(value)+half
        old_lo, old_hi = bounds.get(key,(lo,hi))
        bounds[key] = max(lo,old_lo), min(hi,old_hi)
    return [f"disjoint values for {k}" for k,(lo,hi) in bounds.items() if lo >= hi]


def read(root, path, lines, audit):
    if path.resolve().parent != root.resolve() or path.is_symlink():
        raise ValueError("Keep dossier records inside the session")
    record = json.loads(local(root, path.name))
    extra = {"contract","ablation","previous","prior_status","manifest"} if audit.get("contracts") else set()
    if not isinstance(record, dict) or set(record) - extra - {
        "types","sections","clauses","alternatives","artifacts","replies","figures","critique",
        "falsifiers","negative_results","boundaries","warrants","datasets"
    }:
        raise ValueError("Unknown dossier fields")
    types = record.get("types")
    if not isinstance(types,list) or not types or any(
            not isinstance(t,str) or t not in OBLIGATIONS for t in types):
        raise ValueError("Supply known contribution types")
    files, concerns = {}, []
    if "critique" in record:
        critique = record["critique"]
        if not isinstance(critique, dict):
            raise ValueError("Supply a critique object")
        for field in ("proposition", "population", "comparator", "counterexample", "consequence", "reversal"):
            text(critique, field)
        if "contrary" in critique:
            if not isinstance(critique["contrary"], dict):
                raise ValueError("Supply a contrary passage with a line and quote")
            anchor(critique["contrary"], lines)
        else:
            text(critique, "searched")
        if "absence" in critique:
            scope = critique["absence"]
            if not isinstance(scope,dict) or scope.get("appendix") not in ("searched","absent","unavailable"):
                raise ValueError("Record the appendix search for an absence claim")
            text(scope,"query")
            if scope.get("supplement") not in ("searched","absent","unavailable"):
                raise ValueError("Record supplement availability")
            if "unavailable" in (scope["supplement"],scope["appendix"]) and critique.get("outcome")=="sustained":
                raise ValueError("Unavailable evidence leaves an absence objection uncertain")
        if critique.get("outcome") not in ("sustained", "answered", "uncertain"):
            raise ValueError("Choose sustained, answered or uncertain for the critique")
    for key in ("sections", "clauses"):
        for i, row in enumerate(rows(record,key), 1):
            text(row, "section" if key == "sections" else "text")
            relation = text(row, "relation")
            if relation not in ("supports","contradicts","narrows","unavailable"):
                raise ValueError("Unknown evidence relation")
            if relation != "supports":
                concerns.append(f"{key}/{i} {relation}")
            for optional in ("source","version"):
                if optional in row:
                    text(row,optional)
            if relation == "unavailable":
                if any(k in row for k in ("quote","line","measure","value")):
                    raise ValueError("Unavailable sources cannot have evidence anchors")
                continue
            if key == "sections":
                anchor(row,lines)
            else:
                name = text(row,"source")
                text(row,"version")
                data = local(root,name)
                files[name] = sha256(data).hexdigest()
                anchor(row,data.decode("utf-8").splitlines())
    if not any(r["relation"] != "unavailable" for r in record.get("sections",[])):
        raise ValueError("Anchor at least one manuscript section")
    concerns.extend(disagreements(record["sections"]))
    for row in rows(record,"alternatives"):
        text(row,"explanation")
        text(row,"test")
        if "outcome" in row:
            outcome = text(row, "outcome")
            if outcome not in ("supported","refuted","untested","inconclusive","favored","disfavored"):
                raise ValueError("Unknown alternative outcome")
            if outcome == "untested" and str(row.get("evidence") or "").strip():
                raise ValueError("Untested alternatives cannot carry evidence")
            if outcome in ("supported","refuted"):
                anchor(row, lines)
            if "evidence" in row and outcome not in ("untested",):
                text(row, "evidence")
            if outcome in ("favored","disfavored","inconclusive") and "evidence" not in row:
                raise ValueError("Explain the evidence for an alternative outcome")
        elif "evidence" in row:
            text(row, "evidence")
    for row in rows(record,"falsifiers"):
        criterion = row.get("criterion", row.get("falsifier", row.get("test")))
        if not isinstance(criterion, str) or not criterion.strip():
            raise ValueError("Supply a falsifier criterion")
        outcome = text(row, "outcome")
        if outcome not in ("unreported","tested","refuted","survived","inconclusive"):
            raise ValueError("Unknown falsifier outcome")
        if outcome == "unreported":
            if any(k in row for k in ("line","quote")):
                raise ValueError("Unreported falsifiers cannot have anchors")
        elif outcome in ("tested","refuted","survived"):
            anchor(row, lines)
        elif "line" in row or "quote" in row:
            anchor(row, lines)
    for row in rows(record,"negative_results"):
        result = row.get("result", row.get("finding"))
        if not isinstance(result, str) or not result.strip():
            raise ValueError("Describe the negative or dead-end result")
        outcome = row.get("outcome", "tested")
        if outcome not in ("tested","untested","unreported","inconclusive","failed"):
            raise ValueError("Unknown negative-result outcome")
        if outcome in ("untested","unreported"):
            if any(k in row for k in ("line","quote")):
                raise ValueError("Untested/unreported results cannot have anchors")
        else:
            anchor(row, lines)
    for key, terms in (("boundaries", ("text","boundary","statement")),
                       ("warrants", ("text","warrant","statement"))):
        for row in rows(record, key):
            value = next((row.get(term) for term in terms if isinstance(row.get(term), str) and row.get(term).strip()), None)
            if value is None:
                raise ValueError(f"Describe each {key} record")
            if "line" in row or "quote" in row:
                anchor(row, lines)
    for row in rows(record,"datasets"):
        name = text(row, "file")
        data = local(root, name)
        files[name] = sha256(data).hexdigest()
        for field in ("identifier","license","availability","role"):
            if field in row and (not isinstance(row[field], str) or not row[field].strip()):
                raise ValueError("Use nonempty dataset metadata")
    run_ids = set()
    for row in rows(record,"artifacts"):
        run = text(row,"run")
        if run in run_ids:
            raise ValueError("Reject duplicate artifact run ID")
        run_ids.add(run)
        text(row,"figure")
        if "file" in row:
            name = text(row,"file")
            files[name] = sha256(local(root,name)).hexdigest()
    for row in rows(record,"replies"):
        text(row,"objection")
        text(row,"response")
        if "line" in row or "quote" in row:
            anchor(row,lines)
        else:
            text(row,"pending")
    for row in rows(record,"figures"):
        page, label = row.get("page"), text(row,"label")
        if (type(page) is not int or str(page) not in audit["pages"]
                or label not in audit.get("displays",{}).get(str(page),{})):
            raise ValueError("Link a recorded display on its physical page")
        row["label"] = label
        row["role"] = text(row, "role")
        if "panel" in row and row["role"] in ("plot","table"):
            reads = audit.get("panel_reads",{}).get(str(page),{}).get(label,{})
            if reads and not (row.get("support") == "indeterminate" and row.get("limitation") and row.get("panel") not in reads):
                observation = reads.get(text(row,"panel"))
                if not observation:
                    raise ValueError("Missing panel readout")
                matches = [item for item in rows(record,"artifacts") if item.get("page")==page
                           and item.get("figure")==label and item.get("panel")==row["panel"]]
                if len(matches)!=1 or matches[0]["run"] != observation["run"]:
                    raise ValueError("Panel observation and run ID must agree")
                series = matches[0].get("series")
                if series is not None and (not isinstance(series,dict) or series.get("unit") != observation["unit"]):
                    raise ValueError("Panel observation and series unit must agree")
        if "support" in row:
            if row["support"] not in ("direct","partial","irrelevant","contradiction","indeterminate"):
                raise ValueError("Specify panel support for this claim")
            text(row,"interpretation")
            text(row,"readability")
        if "reading_bounds" in row:
            from research_checks import reduction_bounds
            bounds=row["reading_bounds"]
            if not isinstance(bounds,dict) or not all(isinstance(bounds.get(k),list) and
                    len(bounds[k])==2 and all(isinstance(x,str) for x in bounds[k])
                    for k in ("baseline","proposed")):
                raise ValueError("Use two ordered decimal strings per reading range")
            try:
                low,high=reduction_bounds(bounds["baseline"],bounds["proposed"])
            except (ZeroDivisionError,ValueError):
                raise ValueError("Invalid visual reading bounds") from None
            row["reduction_percent_range"]=[str(low),str(high)]
        if row["role"] not in ROLES:
            raise ValueError("Unknown figure role")
    return dict(record=record,files=files,concerns=concerns)


def panel_gap(record,status):
    """An unreadable panel is never itself proof for or against a claim."""
    expected = {"supported":"supports","invalid":"contradicts"}.get(status)
    sections = record.get("sections",[])
    for f in record.get("figures",[]):
        if f.get("support")!="indeterminate":
            continue
        index = f.get("independent_section")
        if not expected or type(index)!=int or not 1<=index<=len(sections):
            return True
        section = sections[index-1]
        if (section.get("relation")!=expected or not section.get("line") or
                not section.get("quote") or section.get("section")==f.get("label") or
                not all(isinstance(s,str) and s.strip() for s in (
                    f.get("limitation"),f.get("independence"),section.get("scope")))):
            return True
    return False


def issues(root, claim, dossier):
    record = dossier["record"]
    if claim.status == "supported" and (
            record.get("critique",{}).get("outcome")=="sustained" or
            any(f.get("support")=="contradiction" for f in record.get("figures",[]))):
        yield f"Resolve the sustained objection or contradictory figure for {claim.id} before supporting it"
    if claim.status == "supported" and dossier["concerns"]:
        yield f"Reconcile dossier {claim.id} or narrow the claim before supporting it"
    if claim.status == "invalid":
        conflicts = [row for row in dossier["record"].get("sections", [])
                     if row.get("relation") == "contradicts" and row.get("quote")
                     and row.get("line") and isinstance(row.get("scope"), str)
                     and row["scope"].strip()]
        if not conflicts:
            yield f"Missing evidence cannot refute {claim.id}. Anchor a contradiction with a same-scope explanation or mark weak."
    if claim.status in ("invalid", "supported") and panel_gap(record,claim.status):
        yield f"Resolve the quantitative panel limitation or mark {claim.id} weak"
    yield from changed(root, claim.id, dossier)


def changed(root, key, dossier):
    for i,(name,expected) in enumerate(dossier["files"].items(),1):
        try:
            valid = sha256(local(root,name)).hexdigest() == expected
        except (OSError,ValueError):
            valid = False
        if not valid:
            yield f"{key} dossier input {i} changed or missing. Repeat the dossier."


def render(key, dossier):
    r = dossier["record"]
    yield f"### Evidence map {key} · " + ", ".join(r["types"])
    for concern in dossier["concerns"]:
        yield f"- Check · {concern}"
    for item in r["sections"] + r.get("clauses",[]):
        location = f" L{item['line']}" if "line" in item else ""
        if "source" in item:
            location = f" {item['source']} {item.get('version','')}" + location
        yield f"- {item.get('section',item.get('text'))} · {item['relation']}{location}"
    for figure in r.get("figures", []):
        if figure.get("support")=="indeterminate":
            yield f"- {figure['label']} · inspection limit · {figure.get('limitation','unresolved')}"
            if "independent_section" in figure:
                yield f"  - Independent section {figure['independent_section']} · {figure.get('independence','')}"
        if "panel" in figure:
            yield (f"- p. {figure['page']} {figure['label']} ({figure['panel']}) · "
                   f"{figure['role']} · {figure.get('finding', '')}")
    checks = dossier.get("comparisons", {})
    for run, result in checks.get("series", {}).items():
        spec = next(x["series"] for x in r["artifacts"] if x["run"] == run)
        state = "within tolerance" if result["matches"] else "discrepancy"
        method = "weighted mean" if result.get("aggregation") == "weighted_mean" else "mean"
        yield (f"- {run} · {method} {result['mean']} {spec['unit']} across {result['count']} rows "
               f"vs transcribed {spec['plotted']} ± {spec['tolerance']} · {state}")
    for name, ids in checks.get("manifest", {}).items():
        if ids:
            yield f"- Manifest {name} · " + ", ".join(ids)
    for key in checks.get("unmatched_prior", []):
        yield f"- Prior objection absent from this map · {key}"
    for parent, detail in checks.get("lineage", {}).items():
        yield f"- Prior {parent} → {', '.join(detail['successors'])} · {detail['outcome']}"
    for key, result in checks.get("replies", {}).items():
        flags = [result["status"], result["outcome"]]
        if result.get("regression"):
            flags.append("regression")
        if "anchor" in result:
            flags.append("anchor " + result["anchor"])
        yield f"- {key} · " + " · ".join(flags)
    for item in r.get("artifacts",[]):
        yield f"- {item['run']} · {item['figure']} · " + ("file recorded" if "file" in item else "unavailable")
    for item in r.get("datasets",[]):
        yield f"- Dataset {item['file']} · " + " · ".join(str(item.get(k)) for k in ("identifier","license","availability") if item.get(k))
    for item in r.get("falsifiers",[]):
        loc = f"L{item['line']}" if "line" in item else "unreported"
        yield f"- Falsifier · {item.get('criterion', item.get('falsifier', item.get('test')))} · {item['outcome']} · {loc}"
    for item in r.get("negative_results",[]):
        loc = f"L{item['line']} · {item['quote']}" if "line" in item else item.get("outcome", "unreported")
        yield f"- Negative result · {item.get('result', item.get('finding'))} · {loc}"
    for key, label in (("boundaries","Boundary"),("warrants","Warrant")):
        for item in r.get(key,[]):
            value = item.get("text", item.get("boundary", item.get("warrant", item.get("statement"))))
            yield f"- {label} · {value}"
    for item in r.get("replies",[]):
        change = f"L{item['line']}" if "line" in item else "pending · " + item["pending"]
        yield f"- {item['objection']} → {item['response']} · {change}"
    for item in r.get("alternatives",[]):
        yield f"- Alternative · {item['explanation']} · Check · {item['test']}"
        if "outcome" in item and "evidence" in item:
            yield f"  - {item['outcome']} · {item['evidence']}"


def prompts(data):
    record = data["record"]
    return dict(obligations=[OBLIGATIONS[t] for t in record["types"]],
                figures=[dict(f,check=ROLES[f["role"]]) for f in record.get("figures",[])],
                sections=record["sections"],alternatives=record.get("alternatives",[]),
                artifacts=record.get("artifacts",[]),replies=record.get("replies",[]),
                falsifiers=record.get("falsifiers",[]),negative_results=record.get("negative_results",[]),
                boundaries=record.get("boundaries",[]),warrants=record.get("warrants",[]),
                datasets=record.get("datasets",[]))


def add_tasks(log, tasks, bindings):
    from audit import fingerprint
    for key, data in log.audit.get("dossiers",{}).items():
        claim = log.get_claim(key)
        prompt = prompts(data)
        prompt.update(claim=claim.text, verdict=claim.status, reason=claim.verifier_reason)
        if data.get("comparisons"):
            prompt["comparisons"] = data["comparisons"]
        if "critique" in data["record"]:
            prompt["critique"] = data["record"]["critique"]
        for figure in prompt["figures"]:
            page = str(figure["page"])
            tasks["page/"+page]["input"].setdefault("role_checks",[]).append(figure)
        name = "map/"+key
        tasks[name] = dict(input=prompt, instruction=(
            "Audit the verdict and reason against the manuscript. For invalid claims verify the quoted contradiction under matching assumptions and scope. Compare scope, missing qualifiers, "
            "contrary results, plausible alternatives, figure roles and run provenance. Verify "
            "any claimed revisions. Verify independent_section identifies a distinct, same-scope result, not the unreadable panel, its caption or a repetition of the claim. Support only an accurate map, including honest limitations."))
        bindings[name] = fingerprint([data,claim.model_dump(),log.audit.get("science",{}).get(key)])
        for i, clause in enumerate(data["record"].get("clauses",[]),1):
            name = f"clause/{key}/{i}"
            tasks[name] = dict(input=clause, instruction=(
                "Check whether this clause's recorded relation matches the cited version and passage "
                "in context. Check scope and negation. An unavailable passage cannot confirm a claim."))
            bindings[name] = fingerprint([clause,data["files"].get(clause.get("source"))])
