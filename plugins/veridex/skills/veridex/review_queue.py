"""A local handoff ledger. Only the active authorized host performs model work."""

import json
from datetime import datetime, timezone
from uuid import uuid4
import host_review
import discovery
import point_refs
import session_store as store
from venue_policy import digest
from session_policy import check_file

ACTIVE = {"reserved", "unknown", "staged", "unwritten"}


def independence_group(key):
    """A group shared by all reviewers using the same declared host/model."""
    if not isinstance(key, dict):
        raise ValueError("Supply an assignment key")
    return digest([str(key.get("host", "")).casefold().strip(),
                   str(key.get("model", "")).casefold().strip()])


def independent_receipt(key):
    """Structured receipt for a reader; never calls two copies of one model independent."""
    if not isinstance(key, dict):
        raise ValueError("Supply an assignment key")
    group = independence_group(key)
    role = key.get("role")
    independent = bool(role in ("specialist", "discovery")
                       and key.get("exposure") == "fresh-context")
    return dict(
        receipt_id=digest([key.get("assignment"), key.get("attempt"), group]),
        assignment=key.get("assignment"), attempt=key.get("attempt"),
        role=role, host=key.get("host"), model=key.get("model"),
        exposure=key.get("exposure"), independence_group=group,
        independent_pass=independent,
    )


def independent_pair(first, second):
    """True only for two distinct fresh readers with different host/model groups."""
    if not isinstance(first, dict) or not isinstance(second, dict):
        return False
    return bool(first.get("independent_pass") and second.get("independent_pass")
                and first.get("assignment") != second.get("assignment")
                and first.get("attempt") != second.get("attempt")
                and first.get("independence_group") != second.get("independence_group"))


def stamp():
    return datetime.now(timezone.utc).isoformat()


def status(log):
    return {
        state: sum(r["state"] == state for r in log._queue.values())
        for state in (*sorted(ACTIVE), "accepted", "cancelled", "superseded")
    }


def reserve(log, root, budget, role, retry=None, question=None):
    if role not in ("self", "specialist", "discovery"):
        raise ValueError("Unknown assignment role")
    if role != "self" and (
        "delegate" not in log._permit["actions"]
        or "fresh-context" not in log._permit["capabilities"]
    ):
        raise ValueError("Independent review is not authorized or supported")
    blind = role == "discovery"
    if blind and discovery.active(log):
        raise ValueError("Discovery already accepted for this generation")
    if (
        role == "self"
        and "blind-review" in log._permit["capabilities"]
        and not discovery.active(log)
    ):
        raise ValueError("Complete discovery before the self review")
    plan = (
        discovery.plan(log, root, budget)
        if blind
        else host_review.plan(log, root, budget)
    )
    if plan["missing"] or not plan["tasks"]:
        raise ValueError("Complete evidence bindings before reserving work")
    if plan["blocked"]:
        raise ValueError("Resolve disputed evidence before reserving work")
    if (
        (role == "specialist") != bool(question)
        or question
        and question not in plan["tasks"]
    ):
        raise ValueError("Use --question TASK_ID only with --role specialist")
    assigned = [question] if question else plan["tasks"]
    required = {"protected-local", "cloud"}
    if role != "self":
        required.add("fresh-context")
    if any(task.startswith(("page/", "panel/")) for task in assigned):
        required.add("images")
    if not required <= set(log._permit["capabilities"]):
        raise ValueError("Required host capability unavailable")
    binding = digest(plan["tasks"][question]) if question else plan["plan"]
    old = log._queue.get(retry)
    if retry:
        if (
            not old
            or old["state"] != "unknown"
            or old["key"]["generation"] != log.audit.get("generation", 0)
            or old["key"]["plan"] != binding
            or old["key"]["budget"] != budget
            or old["key"]["role"] != role
            or old["key"]["question"] != question
        ):
            raise ValueError(
                "Retry requires the same unknown assignment, role and plan"
            )
        old["state"] = "superseded"
    if any(
        r["state"] in ACTIVE and r["key"]["question"] == question
        for r in log._queue.values()
    ):
        raise ValueError(
            "Assignment pending. Resolve receipt or cancel before another dispatch."
        )
    if role in ("self", "specialist") and any(
        r["state"] == "accepted"
        and r["key"]["role"] == role
        and r["key"]["question"] == question
        and r["key"]["generation"] == log.audit.get("generation", 0)
        and r["key"]["plan"] == plan["plan"]
        for r in log._queue.values()
    ):
        raise ValueError(
            "Assignment already accepted for this plan. Reopen or change evidence; "
            "a disputed evidence map or clause requires new evidence"
        )
    attempt = uuid4().hex
    key = dict(
        version=1,
        session=log._session[0],
        generation=log.audit.get("generation", 0),
        assignment=old["key"]["assignment"] if retry else uuid4().hex,
        attempt=attempt,
        parent=retry,
        question=question,
        plan=binding,
        budget=budget,
        role=role,
        source=log.audit["source"],
        policy=digest(log._permit),
        host=log._permit["host"],
        model=log._permit["model"],
        required_capabilities=sorted(required),
        exposure="fresh-context" if role != "self" else "session",
        confidential=log._permit["confidential"],
    )
    key["independence_group"] = independence_group(key)
    key["independent_pass"] = bool(role in ("specialist", "discovery")
                                   and key["exposure"] == "fresh-context")
    revisions = {k: log.audit.get("question_revisions", {}).get(k, 0) for k in assigned}
    carried = dict(old["answers"]) if retry else {}
    # A changed synthesis invalidates only that task. Reuse provisional
    # fragments only when both the evidence and task fingerprints match.
    if role == "self" and not retry:
        for prior in reversed(list(log._queue.values())):
            if (
                prior["state"] != "superseded"
                or not prior.get("carry")
                or prior["key"]["generation"]
                not in (key["generation"] - 1, key["generation"])
                or prior["key"]["role"] != role
                or prior["key"]["session"] != key["session"]
            ):
                continue
            carried = {
                k: v
                for k, v in prior["answers"].items()
                if k != "synthesis"
                and k != prior.get("invalidated")
                and k in plan["hashes"]
                and prior.get("hashes", {}).get(k) == plan["hashes"][k]
                and prior.get("revisions", {}).get(k) == revisions[k]
                and not point_refs.affected_task(k, log.audit.get("reopened", []))
            }
            prior["carry"] = False
            break
    remaining = {k: plan["tasks"][k] for k in assigned if k not in carried}
    packet = dict(key=key, tasks=remaining)
    if blind:
        packet["sources"] = plan["sources"]
    elif not question:
        packet.update(
            deferred=plan["deferred_extra_checks"],
            schedule=next_checks(plan, log._queue.values(), key),
        )
        packet["schedule"]["required"] = [
            k for k in packet["schedule"]["required"] if k in remaining
        ]
    row = dict(
        key=key,
        state="unwritten",
        answers=carried,
        started=stamp(),
        packet=packet,
        packet_digest=digest(packet),
        revisions=revisions,
        hashes=plan.get("hashes", {}),
        independence=independent_receipt(key),
    )
    if retry and "reader" in old:
        row["reader"] = old["reader"]
    log._queue[attempt] = row
    store.commit(root, log)
    return packet


def materialize(log, root, attempt, output):
    import os

    row = log._queue.get(attempt)
    if not row or row["state"] != "unwritten":
        raise ValueError("Only an unwritten packet can be reissued")
    packet = row["packet"]
    key = row["key"]
    planner = discovery.plan if key["role"] == "discovery" else host_review.plan
    current = planner(log, root, key["budget"])
    binding = (
        digest(current["tasks"].get(key["question"]))
        if key["question"]
        else current["plan"]
    )
    if binding != key["plan"] or key["generation"] != log.audit.get("generation", 0):
        raise ValueError("Assignment changed before delivery. Cancel and replan.")
    if digest(packet) != row["packet_digest"]:
        raise ValueError("Stored packet changed")
    # An empty exclusive placeholder cannot be dispatched. Publish bytes only
    # after durable release. Crash after commit is conservatively ambiguous.
    import tempfile
    import venue_policy

    with store.publication_lock(root) as fd:
        venue_policy.authorize(root)
        with output.open("x") as placeholder:
            inode = os.fstat(placeholder.fileno()).st_ino
        tmp = None
        try:
            with tempfile.NamedTemporaryFile("w", dir=root, delete=False) as stream:
                tmp = type(output)(stream.name)
                json.dump(packet, stream)
                stream.flush()
                os.fsync(stream.fileno())
            row.update(state="reserved", destination=output.name, released=stamp())
            del row["packet"]
            store.commit(root, log)
            with store.connection(root, True) as db:
                if (
                    db.execute("SELECT rev FROM session").fetchone()[0]
                    != log._session[1]
                ):
                    raise ValueError("Reservation changed. Reconcile delivery.")
                if output.lstat().st_ino != inode:
                    raise ValueError("Packet destination changed")
                venue_policy.authorize(root)
                os.replace(tmp, output)
                os.fsync(fd)
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)
            if output.exists() and output.lstat().st_ino == inode:
                output.unlink()
    return {"attempt": attempt, "tasks": len(packet["tasks"])}


def update(log, root, args):
    row = log._queue.get(args.attempt)
    if not row:
        raise ValueError("Unknown attempt")
    state = row["state"]
    if args.action == "receipt":
        if state not in ("superseded", "unknown", "cancelled") or not args.reply:
            raise ValueError("Usage receipt requires an inactive or unknown attempt")
        check_file(root, args.reply)
        from astra_review import unique

        receipt = json.loads(args.reply.read_text(), object_pairs_hook=unique)
        if (
            not isinstance(receipt, dict)
            or set(receipt) != {"attempt", "packet_digest", "units"}
            or receipt["attempt"] != args.attempt
            or receipt["packet_digest"] != row["packet_digest"]
            or type(receipt["units"]) is not int
            or receipt["units"] < 0
        ):
            raise ValueError("Invalid usage receipt")
        if "usage" in row:
            if row["usage"] != receipt:
                raise ValueError("Conflicting usage receipt")
            return "duplicate"
        row["usage"] = receipt
        store.commit(root, log)
        return "usage recorded"
    if state == "unwritten" and args.action == "unknown":
        raise ValueError("Unwritten assignment has no host receipt")
    if args.action in ("cancel", "unknown"):
        if state not in ACTIVE:
            raise ValueError("Closed assignment")
        row["state"] = "cancelled" if args.action == "cancel" else "unknown"
        row["updated"] = stamp()
        store.commit(root, log)
        return row["state"]
    if state == "unwritten":
        raise ValueError("Reissue the unwritten packet before accepting a reply")
    if not args.reply:
        raise ValueError("Supply --reply")
    check_file(root, args.reply)
    from astra_review import unique

    packet = json.loads(args.reply.read_text(), object_pairs_hook=unique)
    if not isinstance(packet, dict) or digest(packet.get("key")) != digest(row["key"]):
        raise ValueError("Reply identity mismatch")
    answers = packet.get("answers")
    if not isinstance(answers, dict) or not answers:
        raise ValueError("Missing answer batch")
    if row["key"]["generation"] != log.audit.get("generation", 0):
        raise ValueError("Stale investigation generation")
    if row["key"]["role"] == "discovery":
        reader = packet.get("reader")
        if (
            not isinstance(reader, str)
            or not reader.strip()
            or not reader.isprintable()
            or len(reader) > 80
            or reader != reader.strip()
            or row.get("reader", reader) != reader
        ):
            raise ValueError("Supply a consistent discovery reader pseudonym")
        row["reader"] = reader
    if state == "accepted" and all(
        row["answers"].get(k) == v and k in row["answers"] for k, v in answers.items()
    ):
        return "duplicate"
    if state not in ACTIVE:
        raise ValueError("Closed assignment or conflicting duplicate")
    key = row["key"]
    blind = key["role"] == "discovery"
    plan = (discovery.plan if blind else host_review.plan)(log, root, key["budget"])
    binding = (
        digest(plan["tasks"].get(key["question"])) if key["question"] else plan["plan"]
    )
    if (
        key["plan"] != binding
        or key["generation"] != log.audit.get("generation", 0)
        or not answers.keys() <= plan["tasks"].keys()
    ):
        raise ValueError("Stale reply or unknown task")
    for k, v in answers.items():
        if not isinstance(v, dict) or (k in row["answers"] and row["answers"][k] != v):
            raise ValueError(
                "Conflicting reply. Preserve dissent and reopen the question."
            )
    if args.action == "stage":
        for task_id, answer in answers.items():
            statuses = (
                ("clear", "issue", "unclear")
                if not key["question"] and task_id.startswith("page/")
                else ("supported", "unsupported", "uncertain")
            )
            if task_id.startswith("domain/"):
                statuses += ("inapplicable",)
            if answer.get("status") not in statuses:
                raise ValueError("Invalid staged answer status")
            if (
                not isinstance(answer.get("finding"), str)
                or not answer["finding"].strip()
            ):
                raise ValueError("Provide a finding for each staged task")
    if blind:
        for unit, answer in answers.items():
            discovery.validate(unit, plan["tasks"][unit], answer)
    if key["question"]:
        if set(answers) != {key["question"]}:
            raise ValueError("Answer the assigned question only")
        answer = answers[key["question"]]
        if (
            answer.get("status") not in (("supported", "unsupported", "uncertain", "inapplicable") if key["question"].startswith("domain/") else ("supported", "unsupported", "uncertain"))
            or not isinstance(answer.get("finding"), str) or not answer["finding"].strip()
            or not isinstance(answer.get("evidence"), list)
            or not answer["evidence"]
        ):
            raise ValueError("Provide a specialist judgment and primary evidence")
        import audit

        lines = audit.source(log, root)
        for entry in answer["evidence"]:
            if (
                not isinstance(entry, dict)
                or type(entry.get("line")) != int
                or not isinstance(entry.get("quote"), str)
                or not entry["quote"].strip()
            ):
                raise ValueError("Cite a numbered source quote")
            audit.quoted_span(lines, entry["line"], entry["quote"])
        row.update(
            state="accepted",
            answers=answers,
            updated=stamp(),
            response_digest=digest(answers),
        )
        log.audit.setdefault("specialists", {})[key["assignment"]] = dict(
            question=key["question"], answer=answer, generation=key["generation"]
        )
        log.audit.setdefault("reviewer_receipts", {})[key["attempt"]] = independent_receipt(key)
        for pending in log._queue.values():
            if pending["key"]["role"] == "self" and pending["state"] in {
                "staged",
                "reserved",
                "unwritten",
            }:
                pending["state"] = "superseded"
                pending["carry"] = True
        store.commit(root, log)
        return "accepted"
    row["answers"].update(answers)
    row["response_digest"] = digest(row["answers"])
    row["state"] = "staged"
    row["updated"] = stamp()
    if row["answers"].keys() == plan["tasks"].keys():
        if blind:
            log.audit["discovery"] = dict(
                generation=key["generation"],
                attempt=key["attempt"],
                reader=row["reader"],
                answers=row["answers"],
            )
            log.audit.setdefault("reviewer_receipts", {})[key["attempt"]] = independent_receipt(key)
            row["state"] = "accepted"
            store.commit(root, log)
            return "accepted"
        previous = log.audit.get("host_review", {}).get("answers", {})
        host_review.apply_packet(log, root, dict(key, answers=row["answers"]))
        for task, prior in previous.items():
            new = row["answers"].get(task)
            if new and prior["status"] != new["status"]:
                log.audit.setdefault("dissent", []).append(
                    dict(task=task, prior=prior, current=new, attempt=key["attempt"])
                )
        row["state"] = "accepted"
        log.audit["accepted_attempt"] = key["attempt"]
        log.audit.setdefault("reviewer_receipts", {})[key["attempt"]] = independent_receipt(key)
        log.audit["reopened"] = []
        log.audit["inventory_rechecks"] = []
    store.commit(root, log)
    return row["state"]


def reopen_question(log, root, question):
    """Invalidate one assignment without cancelling unrelated host work."""
    budget = log.audit.get("host_review", {}).get("budget", 0)
    tasks = host_review.plan(log, root, budget)["tasks"]
    if question not in tasks or question.startswith("challenge/"):
        raise ValueError(
            "Use a current required task. Disputes require changed evidence."
        )
    revisions = log.audit.setdefault("question_revisions", {})
    revisions[question] = revisions.get(question, 0) + 1
    for row in log._queue.values():
        key = row["key"]
        if (
            row["state"] in ACTIVE
            and row["state"] != "unknown"
            and (key["role"] == "self" or key["question"] == question)
        ):
            row["invalidated"] = question
            row["carry"] = row["state"] == "staged" and key["role"] == "self"
            row["state"] = "superseded"
    for opinion in log.audit.get("specialists", {}).values():
        if opinion["question"] == question:
            opinion["superseded"] = True
    log.audit.pop("decision", None)
    log.audit.pop("proofread", None)
    store.commit(root, log)
    return dict(question=question, revision=revisions[question])


def reopen(log, root, *, inventory=False):
    log.audit["generation"] = log.audit.get("generation", 0) + 1
    for row in log._queue.values():
        if row["state"] in ACTIVE and row["state"] != "unknown":
            row["carry"] = bool(inventory and row["state"] == "staged")
            row["state"] = "superseded"
        elif not inventory or row.get("carry"):
            row["carry"] = False
    log.audit.pop("decision", None)
    store.commit(root, log)


def next_checks(plan, history, key):
    """Return unresolved work before optional challenges, never count retries as new reads."""
    accepted = {
        k
        for attempt in history
        if attempt["state"] == "accepted"
        and attempt["key"]["generation"] == key["generation"]
        and attempt["key"]["plan"] == key["plan"]
        for k, v in attempt["answers"].items()
        if v.get("status") in ("supported", "clear")
    }
    return dict(
        required=[k for k in plan["pending"] if not k.startswith("challenge/")],
        disputes=plan["pinned"],
        blocked=plan["blocked"],
        optional=[k for k in plan["deferred_extra_checks"] if k not in accepted],
    )
