"""Review obligations for sessions explicitly initialized with --contracts."""
from hashlib import sha256
from reconciliation import compare

from dossier import OBLIGATIONS, anchor, local
from science import text

FIELDS = {"sections": ("sections", "section"), "clauses": ("clauses", "text"),
          "runs": ("artifacts", "run"), "objections": ("replies", "objection")}
PROMPTS = {
    "alternative": ("alternatives", "Attempt to falsify the preferred explanation. Check whether the stated test distinguishes the alternatives and report remaining uncertainty."),
    "artifact": ("artifacts", "Trace this run to its configuration, result and figure. Check that missing inputs are disclosed and that no unobserved output is claimed."),
    "revision": ("replies", "Check the actual revision against the objection. Separate a pending promise from an anchored change."),
}
DISPUTABLE = ("challenge/", "citation/", "map/", "clause/", "alternative/", "artifact/", "revision/", "obligation/")


def names(value):
    if not isinstance(value, list) or not all(isinstance(v,str) and v.strip() for v in value):
        raise ValueError("Use lists of nonempty names in the evidence contract")
    result = {v.strip() for v in value}
    if len(result) != len(value):
        raise ValueError("Remove duplicate contract names")
    return result


def validate(root, data, lines, previous):
    record = data["record"]
    spec = record.get("contract")
    if not isinstance(spec,dict) or set(spec) - (set(FIELDS) | {"component"}):
        raise ValueError("Supply a valid evidence contract")
    old = previous["record"] if previous else {}
    if not set(old.get("types",[])) <= names(record["types"]):
        raise ValueError("Cannot withdraw contribution types")
    for field,(collection,key) in FIELDS.items():
        declared = names(spec.get(field))
        actual = [text(item,key) for item in record.get(collection,[])]
        if field in ("runs","objections") and len(actual) != len(set(actual)):
            raise ValueError("Remove duplicate run or objection IDs")
        if not set(old.get("contract",{}).get(field,[])) <= declared:
            raise ValueError("Cannot withdraw prior contract obligations")
        if declared != set(actual):
            raise ValueError(f"Evidence contract mismatch for {field}")
        spec[field] = sorted(declared)
    if not record.get("alternatives"):
        raise ValueError("The contract needs a competing explanation and discriminating test")
    component = text(spec,"component") if "component" in spec else None
    if old.get("contract",{}).get("component") not in (None,component):
        raise ValueError("Cannot withdraw component credit")
    if component:
        spec["component"] = component
        ablation = record.get("ablation")
        if not isinstance(ablation,dict) or "method" not in record["types"]:
            raise ValueError("Component credit needs a method ablation record")
        if "missing" in ablation:
            text(ablation,"missing")
            if set(ablation) != {"missing"}:
                raise ValueError("An unavailable ablation has no measurements")
            data["concerns"].append("ablation unavailable")
        else:
            anchor(ablation,lines)
            changed = names(ablation.get("changed"))
            if changed != {component}:
                data["concerns"].append("joint ablation or no isolated component test")
    elif "ablation" in record:
        raise ValueError("Declare the target component for this ablation")
    for item in record.get("artifacts",[]):
        if "file" not in item:
            text(item,"missing")
            if "config" in item or "revision" in item:
                raise ValueError("Separate absent outputs from supplied run records")
            continue
        if "missing" in item:
            raise ValueError("A supplied output cannot be marked missing")
        text(item,"revision")
        config = text(item,"config")
        data["files"][config] = sha256(local(root,config)).hexdigest()
    for reply in record.get("replies",[]):
        if "line" in reply and "pending" in reply:
            raise ValueError("Use either an anchored change or a pending response")

    compare(root, data)

def coverage(audit, claims):
    if not audit.get("contracts"):
        return
    maps = audit.get("dossiers",{})
    if not claims:
        yield "Record the central manuscript claims"
    for key in claims:
        if key not in maps:
            yield f"Missing evidence contract {key}"
    roles, covered = {}, set()
    for data in maps.values():
        for figure in data["record"].get("figures",[]):
            key = str(figure["page"]),figure["label"]
            covered.add(key)
            if figure["role"] in ("plot", "table"):
                reads = audit.get("panel_reads", {}).get(key[0], {}).get(key[1], {})
                panel = figure.get("panel")
                if not isinstance(panel, str) or not panel.strip() or panel not in reads:
                    if not (figure.get("support") == "indeterminate" and
                            isinstance(figure.get("limitation"), str) and figure["limitation"].strip()):
                        yield f"Record panel_read or an indeterminate limitation for {key[1]} on page {key[0]}"
            if "panel" in figure and not isinstance(figure["panel"], str):
                yield "Use a named panel"
                continue
            key += (figure.get("panel"),)
            if roles.setdefault(key,figure["role"]) != figure["role"]:
                yield f"Conflicting display roles on page {key[0]}"
    for page, labels in audit.get("panel_reads",{}).items():
        for label, panels in labels.items():
            for panel in panels:
                if roles.get((page,label,panel)) not in ("plot","table"):
                    yield f"Link panel readout on page {page} to a quantitative evidence map"
    for page,displays in audit.get("displays",{}).items():
        for label,item in displays.items():
            if item.get("status") != "mention" and (page,label) not in covered:
                yield f"Assign a display role on page {page}"


def tasks_for(log, tasks, bindings):
    if not log.audit.get("contracts"):
        return
    from audit import fingerprint
    for key,data in log.audit.get("dossiers",{}).items():
        record = data["record"]
        base = tasks["map/"+key]["input"]
        base.update(contract=record["contract"],ablation=record.get("ablation"))
        comparisons = data.get("comparisons", {})
        if comparisons:
            base["comparisons"] = comparisons
            tasks["map/"+key]["instruction"] += (
                " Resolve or disclose manifest differences, plot discrepancies, unmatched prior "
                "issues, regressions and reused anchors. A new phrase cannot prove an experiment.")
        for kind in record["types"]:
            name = f"obligation/{key}/{kind}"
            if log._session:
                base["applicability"]="Identify the exact inference requiring this evidence, valid alternatives, and what survives without it."
            tasks[name] = dict(instruction=OBLIGATIONS[kind]+" Check omitted failures and scope limitations. "+base.get("applicability",""),
                               input=dict(claim=base["claim"],sections=base["sections"],
                                          ablation=base["ablation"],contract=base["contract"]))
            bindings[name] = bindings["map/"+key]
        for prefix,(collection,instruction) in PROMPTS.items():
            for i,item in enumerate(record.get(collection,[]),1):
                name = f"{prefix}/{key}/{i}"
                tasks[name] = dict(instruction=instruction,input=dict(claim=base["claim"],item=item))
                if comparisons and prefix in ("artifact", "revision"):
                    tasks[name]["input"]["comparisons"] = comparisons
                bindings[name] = fingerprint([item,data["files"],record["sections"],comparisons])
