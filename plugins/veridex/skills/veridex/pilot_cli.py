"""Opt-in command surface for the venue-bound SQLite pilot."""

import json
from pathlib import Path
import audit
import review_queue
import session_store as store
import session_policy
import venue_policy

COMMANDS = {
    "suspend",
    "resume",
    "snapshot",
    "restore",
    "migrate",
    "upgrade",
    "reserve",
    "handoff",
    "reopen",
    "proofread",
    "inventory",
}


def commands(sub):
    for name in (
        "preflight",
        "suspend",
        "migrate",
        "upgrade",
        "snapshot",
        "restore",
        "resume",
        "reserve",
        "handoff",
        "reopen",
        "proofread",
        "inventory",
    ):
        p = sub.add_parser(name)
        if name in ("preflight", "migrate"):
            p.add_argument("--permit", type=Path, required=True)
        if name in ("migrate", "snapshot", "restore", "upgrade"):
            p.add_argument("--destination", type=Path, required=True)
        if name == "reopen":
            p.add_argument(
                "--question", help="Reopen just this host task and its synthesis"
            )
        if name == "restore":
            p.add_argument(
                "--assets",
                type=Path,
                help="JSON mapping recorded SHA-256 digests to relocated original paths",
            )
            p.add_argument(
                "--pdf", type=Path, help="Relocated original PDF with matching digest"
            )
        if name == "reserve":
            p.add_argument("--budget", type=int, default=12)
            p.add_argument(
                "--role", choices=["self", "specialist", "discovery"], default="self"
            )
            p.add_argument("--retry")
            p.add_argument("--reissue")
            p.add_argument("--question")
            p.add_argument("--output", type=Path, required=True)
        if name == "handoff":
            p.add_argument("action", choices=["stage", "unknown", "cancel", "receipt"])
            p.add_argument("attempt")
            p.add_argument("--reply", type=Path)
        if name == "proofread":
            p.add_argument("--no-evidence", action="store_true")
            group = p.add_mutually_exclusive_group(required=True)
            group.add_argument("--output", type=Path)
            group.add_argument("--reply", type=Path)
        if name == "inventory":
            p.add_argument("--record", type=Path, required=True)


def intake(args):
    grant = venue_policy.declaration(args.permit)
    if (
        args.policy
        or args.force
        or not args.dir
        or not args.contracts
        or grant["role"] != ("assigned" if args.assigned else "author")
        or args.confidential != grant["confidential"]
        or grant["scale"] != (args.journal or args.conference or "unscored")
        or (args.allow_search and "search" not in grant["actions"])
    ):
        raise ValueError(
            "Use --dir, --contracts and matching pilot venue, privacy and role"
        )
    if grant["scale"] == "unscored":
        args.conference = "unscored"
    if Path(args.dir).resolve() in args.permit.resolve().parents:
        raise ValueError("Keep the permit outside the review")
    return grant


def guard(root, args):
    if not store.pilot(root):
        return
    op = "export" if args.command in ("finalize", "export") else "review"
    _, g = venue_policy.authorize(root, op)
    if (root / ".snapshot").exists() and args.command != "restore":
        raise ValueError("Read-only snapshot. Restore into a new directory.")
    if args.command in (
        "init",
        "set_conference",
        "set_journal",
        "second_pass",
        "host_review",
    ):
        raise ValueError(
            "Pilot requires a new venue session or a reserved host handoff"
        )
    if getattr(args, "cloud", None) and (
        args.cloud != g["host"] or args.cloud_model != g["model"]
    ):
        raise ValueError("Use the approved host and model")
    if args.command == "host_plan" and args.output:
        session_policy.check_file(root, args.output, new=True)
    if (
        args.command in ("visual", "display", "panel_read")
        and "images" not in g["capabilities"]
    ):
        raise ValueError("Image inspection unavailable on declared host")
    if args.command == "decision" and g["scale"] == "unscored" and not args.abstain:
        raise ValueError("Missing scale. Use --abstain")
    if (
        args.command == "outline"
        and g["scale"] == "unscored"
        and args.section == "overall_score"
    ):
        raise ValueError("No verified score scale")


def progress(log, root):
    import discovery

    counts = review_queue.status(log)
    issues = audit.issues(log, root)
    complete = not issues
    if complete:
        import review_scope

        if not review_scope.verified(log, root):
            issues.append("Verify report sentences with proofread")
    decision = log.audit.get("decision", {})
    import readiness
    report = readiness.summary(log, root)
    return dict(
        revision=log._session[1],
        report_status=report["report_status"],
        blocker_ids=report["blocker_ids"],
        investigation_complete=complete,
        proof_complete=not issues,
        complete=not issues,
        pending_attempts=[
            k for k, r in log._queue.items() if r["state"] in review_queue.ACTIVE
        ],
        released_packets={
            k: {"digest": r["packet_digest"], "destination": r.get("destination")}
            for k, r in log._queue.items()
            if r["state"] == "reserved"
        },
        usage_pending=[
            k
            for k, r in log._queue.items()
            if r["state"] in ("unknown", "superseded", "cancelled")
            and "usage" not in r
            and "released" in r
        ],
        unwritten=[k for k, r in log._queue.items() if r["state"] == "unwritten"],
        discovery_required="blind-review" in log._permit["capabilities"],
        discovery_complete=bool(discovery.active(log)),
        discovery_candidates=sum(
            len(v["candidates"])
            for v in discovery.active(log).get("answers", {}).values()
        ),
        retries=sum(bool(r["key"]["parent"]) for r in log._queue.values()),
        confirmed_replies=sum(len(r["answers"]) for r in log._queue.values()),
        storage_bytes=(root / store.DB).stat().st_size,
        recommendation_available=not issues and not decision.get("abstain", True),
        export_allowed=not issues and "export" in log._permit["actions"],
        blockers=issues,
        assignments=counts,
        automatic_restart=False,
        retained=len(log.audit.get("checks", {})),
        reopened=log.audit.get("reopened", []),
        pending_source_reviews=log.audit.get("inventory_rechecks", []),
        next_action=(
            "Reissue unwritten packet"
            if counts["unwritten"]
            else "Reconcile unknown receipt"
            if counts["unknown"]
            else issues[0]
            if issues
            else "Review complete"
        ),
    )


def run(args, root, legacy_loader, formatter):
    cmd = args.command
    if cmd != "migrate" and not store.pilot(root):
        raise ValueError("This operation requires a pilot session. Migrate the legacy session first.")
    if cmd == "suspend":
        import os

        with store.publication_lock(root) as fd:
            venue_policy.authorize(root)
            (root / ".veridex-suspended").touch(mode=0o600, exist_ok=False)
            os.fsync(fd)
        return {"suspended": True}
    if cmd in ("migrate", "snapshot", "restore", "upgrade"):
        import session_migration

        session_migration.transfer(root, args.destination, args, legacy_loader)
        return {"operation": cmd, "verified": True}
    log = store.load(root)
    if cmd == "resume":
        return progress(log, root)
    if cmd == "reserve":
        session_policy.check_file(root, args.output, new=True)
        if args.reissue:
            if args.retry or args.question:
                raise ValueError("Do not combine reissue with a new assignment")
            return review_queue.materialize(log, root, args.reissue, args.output)
        packet = review_queue.reserve(
            log, root, args.budget, args.role, args.retry, args.question
        )
        return review_queue.materialize(
            log, root, packet["key"]["attempt"], args.output
        )
    if cmd == "handoff":
        return {"state": review_queue.update(log, root, args)}
    if cmd == "proofread":
        import review_scope

        return review_scope.check_report(log, root, args, formatter)
    if cmd == "reopen" and args.question:
        return review_queue.reopen_question(log, root, args.question)
    if cmd == "inventory":
        import review_scope

        review_scope.replace(log, root, args.record)
    review_queue.reopen(log, root, inventory=cmd == "inventory")
    return {"generation": log.audit["generation"]}
