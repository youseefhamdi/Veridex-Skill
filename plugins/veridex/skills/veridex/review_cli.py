#!/usr/bin/env python3
"""CLI wrapper for ReviewLog — provides persistent state via JSON serialization.

Usage:
    python review_cli.py init paper.pdf              # creates review_<name>/ with paper.md + review_log.json
    python review_cli.py add_claim --text "..." --section "§1" --claim_type empirical
    python review_cli.py finalize                    # export review.md, print review + output path

The agent reads paper.md directly using its Read/Grep tools.
State is stored in an output directory (auto-detected or specified via --dir).
"""

from __future__ import annotations

import argparse
from typing import TYPE_CHECKING
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
from pathlib import Path
import tempfile
import json
import os
import re
import sys
from stat import S_ISREG

if TYPE_CHECKING:
    from reviewer_memory import ReviewLog

# reviewer_memory.py sits next to this file
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit
import session_policy
import sqlite3
import session_store
import venue_policy
import journals
from rating_scales import CONFERENCE_SCALES, DEFAULT_CONFERENCE, format_score_with_scale, get_valid_scores


_STRICT_ENTRY = False
STATE_FILE = "review_log.json"
PAPER_FILE = "paper.md"
REVIEW_FILE = "review.md"
STEPS_FILE = "steps.jsonl"
STEPS_MD = "steps.md"


def get_output_dir(args) -> str:
    """Get output directory from --dir flag. Required for all commands except init."""
    d = getattr(args, "dir", None)
    if not d:
        print("Error: --dir is required. Pass the output directory created by 'init'.", file=sys.stderr)
        sys.exit(1)
    return os.path.abspath(d)


def load_log(output_dir: str) -> ReviewLog:
    from reviewer_memory import ReviewLog
    directory = Path(output_dir)
    if session_store.pilot(directory):
        return session_store.load(directory)
    session_policy.check_permissions(directory)
    session_policy.check_file(directory, directory / STATE_FILE)
    marker = directory / ".confidential"
    marked = marker.exists() or marker.is_symlink()
    if marked:
        session_policy.check_marker(directory, marker)
    path = os.path.join(output_dir, STATE_FILE)
    if not os.path.exists(path):
        print(f"Error: {STATE_FILE} not found in {output_dir}. Run 'init' first.", file=sys.stderr)
        sys.exit(1)
    with open(path) as f:
        raw = f.read()
    try:
        log = ReviewLog.model_validate_json(raw)
    except Exception:
        raise ValueError("Invalid session state") from None
    log._legacy_digest = audit.digest(raw.encode())
    from assigned_policy import enforce
    enforce(log.audit.get("policy") or {})
    if log.audit.get("confidential"):
        if not marked:
            raise ValueError("Restore the missing confidential session marker")
        session_policy.check_permissions(directory)
        for name in (STATE_FILE, PAPER_FILE, STEPS_FILE, STEPS_MD, "verification_usage.jsonl"):
            path = directory / name
            if path.exists() or path.is_symlink():
                session_policy.check_file(directory, path)
    if marked and not log.audit.get("confidential"):
        raise ValueError("Confidential session marker and log disagree")
    return log


def _strip_rl_fields(data: dict) -> dict:
    """Remove RL-training-specific fields from serialized ReviewLog.

    These fields (step counters, section_visits, search_history, etc.) are used
    by the RL training pipeline but are always null/empty in CLI skill use.
    """
    # Top-level ReviewLog fields
    for key in ("section_visits", "search_history", "current_iteration"):
        data.pop(key, None)

    # Per-entry step fields
    for claim in data.get("claims", []):
        claim.pop("step", None)
        claim.pop("status_updated_step", None)
    for question in data.get("questions", []):
        question.pop("step", None)
    for note in data.get("notes", []):
        note.pop("step", None)

    # ReviewOutline fields
    outline = data.get("review_outline", {})
    outline.pop("summary_step", None)
    outline.pop("overall_score_step", None)
    for section in ("strengths", "weaknesses", "questions"):
        for item in outline.get(section, []):
            item.pop("step", None)
            item.pop("human_point", None)

    return data


def save_log(log: ReviewLog, output_dir: str):
    root = Path(output_dir)
    if log._session:
        session_store.commit(root,log)
        return
    if session_store.pilot(root):
        raise ValueError("Cannot save a legacy log over a pilot")
    from contextlib import ExitStack
    with ExitStack() as stack:
        if os.name == "posix":
            import fcntl
            fd=os.open(root,os.O_RDONLY)
            stack.callback(os.close,fd)
            fcntl.flock(fd,fcntl.LOCK_EX)
        path=root/STATE_FILE
        if log._legacy_digest and audit.digest(path.read_text().encode())!=log._legacy_digest:
            raise ValueError("Stale session revision. Reload before retrying.")
        _save_legacy(log,output_dir)
        log._legacy_digest=audit.digest(path.read_text().encode())


def _save_legacy(log,output_dir):
    path = os.path.join(output_dir, STATE_FILE)
    moved = []
    if log.audit.get("exports") and os.path.isfile(path):
        previous = load_log(output_dir)
        if (audit.decision_key(previous) != audit.decision_key(log)
                or previous.audit.get("decision") != log.audit.get("decision")):
            archive = Path(tempfile.mkdtemp(prefix=".superseded-", dir=output_dir))
            for name in previous.audit.get("exports", []):
                target = Path(output_dir) / name
                if (Path(name).name == name and name.endswith(".md") and name != PAPER_FILE
                        and target.is_file()):
                    moved.append((target,archive/name))
            log.audit["exports"] = []
            print(f"Superseded reviews archived at {archive}")
    data = log.model_dump()
    data = _strip_rl_fields(data)
    with tempfile.NamedTemporaryFile("w", dir=output_dir, delete=False, encoding="utf-8") as f:
        json.dump(data, f, separators=(",", ":"), ensure_ascii=False)
    try:
        for original, archived in moved:
            original.rename(archived)
        os.replace(f.name, path)
    except OSError:
        for original, archived in moved:
            if archived.exists():
                archived.rename(original)
        raise
    finally:
        Path(f.name).unlink(missing_ok=True)


def split_list(value: str) -> list:
    """Split comma-separated string into list, stripping whitespace."""
    if not value:
        return []
    return [v.strip() for v in value.split(",") if v.strip()]


def split_ops(value: str) -> list:
    """Split semicolon-separated ops, so a single op may contain commas ('resolve_question Q6,Q7')."""
    if not value:
        return []
    return [v.strip() for v in value.split(";") if v.strip()]


def convert_pdf_to_text(pdf_path: str) -> str:
    """Read geometrically sorted text using the same isolated intake gate."""
    from pdf_guard import LIMIT, parse
    import text_guard
    return "\n\n".join(parse(text_guard.read_regular_bytes(pdf_path, LIMIT), "sorted"))


def resolve_tex_inputs(tex_path: str, *, missing=None) -> str:
    r"""Expand \input/\include with fd-safe containment and size limits."""
    import text_guard
    return text_guard.resolve_tex_inputs(tex_path, missing=missing)


def make_output_dir_name(paper_path: str) -> str:
    """Derive output directory name from paper filename.

    e.g. 'my_paper.pdf' -> 'review_my_paper'
    """
    base = os.path.splitext(os.path.basename(paper_path))[0]
    # Clean up: replace spaces/special chars with underscores
    clean = re.sub(r'[^\w\-]', '_', base).strip('_')
    # Truncate long names
    if len(clean) > 60:
        clean = clean[:60].rstrip('_')
    return f"review_{clean}"


def _item_refs(item) -> list:
    """All evidence IDs referenced by an outline item, in tag order."""
    return list(item.related_claims) + list(item.related_questions) + list(item.related_notes)


def _format_item_with_links(item) -> str:
    """Render an outline item with its evidence tags as clickable anchor links."""
    refs = _item_refs(item)
    if not refs:
        return item.text
    links = ", ".join(f"[{r}](#{r.lower()})" for r in refs)
    return f"{item.text} [{links}]"


def _ref_sort_key(ref_id: str):
    """Sort evidence IDs as C1..Cn, then Q1..Qn, then N1..Nn."""
    order = {"C": 0, "Q": 1, "N": 2}
    m = re.match(r"([CQN])(\d+)$", ref_id)
    if not m:
        return (3, 0, ref_id)
    return (order[m.group(1)], int(m.group(2)), ref_id)


def _format_evidence_section(log: ReviewLog) -> list:
    """Build the Evidence appendix: one anchored entry per referenced record."""
    outline = log.review_outline
    referenced = set()
    for section in (outline.strengths, outline.weaknesses, outline.questions):
        for item in section:
            referenced.update(_item_refs(item))
    if not referenced:
        return []

    parts = ["## Evidence\n"]
    for ref_id in sorted(referenced, key=_ref_sort_key):
        anchor = f'<a id="{ref_id.lower()}"></a>'
        if ref_id.startswith("C"):
            claim = log.get_claim(ref_id)
            if claim is None:
                continue
            parts.append(f'{anchor}**{ref_id}** · claim ({claim.status}) · {claim.section}')
            parts.append(f"> {claim.text}")
            if claim.verifier_reason:
                parts.append(f">\n> *Verification:* {claim.verifier_reason}")
        elif ref_id.startswith("Q"):
            question = log.get_question(ref_id)
            if question is None:
                continue
            parts.append(f'{anchor}**{ref_id}** · question ({question.status}) · {question.source_section}')
            parts.append(f"> {question.question}")
            if question.answer:
                sections = f" ({', '.join(question.answer_sections)})" if question.answer_sections else ""
                parts.append(f">\n> *Answer:* {question.answer}{sections}")
        elif ref_id.startswith("N"):
            note = log.get_note(ref_id)
            if note is None:
                continue
            tags = f" · {', '.join(note.tag)}" if note.tag else ""
            parts.append(f'{anchor}**{ref_id}** · note · {note.section}{tags}')
            parts.append(f"> {note.text}")
        parts.append("")
    return parts


def format_review(log: ReviewLog, include_evidence: bool = True, *, origins=None) -> str:
    """Format the review outline as a clean markdown review.

    When include_evidence is True, each strength/weakness/question is
    annotated with links (e.g. [C3]) that jump to an Evidence appendix
    describing the underlying claim/question/note records.
    """
    outline = log.review_outline
    parts = ["# Veridex · Scientific peer review", ""]

    def emit(key, text):
        if origins is not None:
            start = sum(len(part) + 1 for part in parts)
            origins.append((start, start + len(text), key))
        parts.append(text)

    if outline.summary:
        parts.append("## Summary\n")
        emit("summary", outline.summary)
        parts.append("")

    for prefix, field in audit.SECTIONS.items():
        items = getattr(outline, field)
        if not items:
            continue
        title = "Questions for Authors" if field == "questions" else field.title()
        parts.append(f"## {title}\n")
        for index, item in enumerate(items, 1):
            label = ""
            if include_evidence and log.conference in journals.JOURNALS:
                point = f"{prefix}{index}"
                label = f'<a id="point-{point}"></a>**{point}** '
            emit(f"{prefix}{index}", "- " + label + (_format_item_with_links(item) if include_evidence else item.text))
        parts.append("")

    if outline.overall_score is not None:
        parts.append("## Overall Score\n")
        emit("score", format_score_with_scale(outline.overall_score, log.conference))
        parts.append("")

    if include_evidence:
        current = "template"
        for part in _format_evidence_section(log):
            anchor = re.match(r'<a id="([cqn]\d+)">', part)
            if anchor:
                current = "record/" + anchor[1].upper()
            emit(current, part)

    return "\n".join(parts)


# --- Commands ---

def cmd_init(args):
    if args.confidential and (args.allow_search or args.layout):
        raise ValueError("Confidential sessions disable external search and optional layout extraction")
    if args.pilot:
        import pilot_cli as pilot
        policy=pilot.intake(args)
    else:
        if args.permit:
            raise ValueError("--permit requires --pilot")
        policy = session_policy.intake(args)
    if args.contracts and args.pdf and not args.confirm_pair:
        raise ValueError("Check title, revision, page correspondence, signs and units before --confirm-pair")
    if args.confirm_pair and not args.pdf:
        raise ValueError("--confirm-pair requires --pdf")
    if args.confidential or args.pilot:
        # Validate the actual destination parent before reading any source bytes.
        parent = Path(args.dir).absolute().parent if getattr(args, "dir", None) else Path.cwd()
        if not parent.exists():
            parent.mkdir(parents=True, exist_ok=True)
            if os.name == "posix":
                try:
                    parent.chmod(0o700)
                except OSError:
                    pass
        session_policy.check_parent(parent / "session")
    input_path = args.paper
    if not os.path.exists(input_path):
        print(f"Error: path not found: {input_path}", file=sys.stderr)
        sys.exit(1)

    # If a directory is given, look for main.tex inside it
    if os.path.isdir(input_path):
        candidates = ["main.tex", "paper.tex", "manuscript.tex"]
        found = None
        for c in candidates:
            p = os.path.join(input_path, c)
            if os.path.isfile(p):
                found = p
                break
        if found is None:
            # Fall back to any .tex file
            tex_files = [f for f in os.listdir(input_path) if f.endswith(".tex")]
            if len(tex_files) == 1:
                found = os.path.join(input_path, tex_files[0])
            elif len(tex_files) > 1:
                print(
                    f"Error: directory contains multiple .tex files: {tex_files}\n"
                    f"  Pass the root .tex file explicitly, e.g.:\n"
                    f"  python review_cli.py init {input_path}/main.tex",
                    file=sys.stderr,
                )
                sys.exit(1)
            else:
                print(f"Error: no .tex file found in {input_path}", file=sys.stderr)
                sys.exit(1)
        input_path = found
        if not args.confidential:
            print(f"Found root tex file: {input_path}")

    if args.confidential:
        session_policy.check_source(Path(input_path), strict=True)
        if args.pdf:
            session_policy.check_source(Path(args.pdf), strict=True)

    # Stage a replacement only after the input has been validated.
    explicit_dir = getattr(args, "dir", None)
    if explicit_dir:
        output_dir = os.path.abspath(explicit_dir)
    else:
        if args.confidential:
            from secrets import token_hex
            output_dir = os.path.join(os.getcwd(), "review_" + token_hex(6))
        else:
            output_dir = os.path.join(os.getcwd(), make_output_dir_name(input_path))

    state_path = os.path.join(output_dir, STATE_FILE)
    if os.path.exists(state_path) and not args.force:
        print(f"{state_path} already exists. Use --force to overwrite.", file=sys.stderr)
        sys.exit(1)

    root = Path(output_dir)
    if args.confidential or args.pilot:
        session_policy.check_parent(root)
    root.parent.mkdir(parents=True, exist_ok=True)
    if args.confidential or args.pilot:
        session_policy.check_parent(root)
    if root.is_symlink() or (root.exists() and not root.is_dir()):
        raise ValueError("Use a dedicated output directory")
    if root.exists() and any(root.iterdir()):
        if not args.force or not Path(state_path).is_file() or not (root / PAPER_FILE).is_file():
            raise ValueError("Choose an empty folder or --force an existing review session")
        if not args.confidential and ((root / ".confidential").exists() or
                                      load_log(str(root)).audit.get("confidential")):
            raise ValueError("Cannot downgrade a confidential session. Choose a new directory.")
        if root.resolve() in (Path(input_path).resolve().parents) or root.resolve() in (
                Path.cwd().resolve(), *Path.cwd().resolve().parents):
            raise ValueError("Use a dedicated session folder outside the input and working directories")

    ext = os.path.splitext(input_path)[1].lower()
    try:
        source_stat = Path(input_path).stat()
    except OSError:
        raise ValueError("Use a readable regular source file") from None
    if (
        Path(input_path).is_symlink()
        or not S_ISREG(source_stat.st_mode)
        or source_stat.st_size == 0
    ):
        raise ValueError("Use a nonempty regular source file")
    if ext == ".pdf" and source_stat.st_size > 64 * 1024 * 1024:
        raise ValueError("PDF must be nonempty and at most 64 MiB")
    if ext != ".pdf" and source_stat.st_size > 32 * 1024 * 1024:
        raise ValueError("Source must be nonempty and at most 32 MiB")
    if args.pdf:
        pdf_source = Path(args.pdf)
        try:
            pdf_stat = pdf_source.stat()
        except OSError:
            raise ValueError("Use a readable regular PDF") from None
        if (
            pdf_source.is_symlink()
            or not S_ISREG(pdf_stat.st_mode)
            or pdf_stat.st_size == 0
            or pdf_stat.st_size > 64 * 1024 * 1024
        ):
            raise ValueError("PDF must be a regular file at most 64 MiB")

    if ext == ".pdf" or args.pdf:
        try:
            import pymupdf
        except ImportError as error:
            raise ValueError("PDF review requires pymupdf>=1.24") from error

    import text_guard

    pdf_data = page_texts = None
    text_findings = []
    missing_includes = []
    if ext == ".pdf":
        pdf_data = text_guard.read_regular_bytes(input_path, 64 * 1024 * 1024)
        page_texts = audit.extract_pages(pdf_data)
        if args.layout:
            from pdf_guard import parse
            text = "\n\n".join(parse(pdf_data, "sorted"))
        else:
            text = "\n\n".join(page_texts)
    elif ext == ".tex":
        if not args.confidential:
            print(f"Resolving \\input/\\include in {input_path}...")
        expanded = resolve_tex_inputs(input_path, missing=missing_includes)
        sanitized = text_guard.sanitize_text(expanded, "tex")
        if sanitized.quarantined:
            raise text_guard.TextQuarantine(sanitized)
        text = sanitized.text
        text_findings = list(sanitized.findings)
    elif ext in (".md", ".txt", ".markdown"):
        kind = "md" if ext in (".md", ".markdown") else "text"
        sanitized = text_guard.load_text(input_path, kind)
        if sanitized.quarantined:
            raise text_guard.TextQuarantine(sanitized)
        text = sanitized.text
        text_findings = list(sanitized.findings)
    else:
        print(f"Error: unsupported format '{ext}'. Use .pdf, .tex, or .md", file=sys.stderr)
        sys.exit(1)

    if args.contracts and not any(ch.isalnum() for ch in text):
        raise ValueError("No usable text for evidence maps. Verify a transcription and use init checked.md --contracts --pdf original.pdf --confirm-pair with the same privacy and venue flags.")
    conf = args.journal or args.conference or DEFAULT_CONFERENCE
    pdf = input_path if ext == ".pdf" else args.pdf
    if ext == ".pdf" and args.pdf:
        raise ValueError("Use --pdf only with text or LaTeX input")
    if args.confidential or args.pilot:
        session_policy.check_parent(root)
    with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
        staged = Path(tmp) / "session"
        staged.mkdir(mode=0o700)
        (staged / PAPER_FILE).write_bytes(text.encode())
        if pdf and root.resolve() in Path(pdf).resolve().parents:
            raise ValueError("Keep the source PDF outside the session directory")
        state = audit.prepare(staged, text, pdf, args.allow_search,
                                  pdf_data=pdf_data, page_texts=page_texts)
        if missing_includes or text.startswith("% [review_cli] file not found:"):
            state["incomplete_latex"] = True
        if text_findings:
            state["text_security"] = {
                "summary": text_guard.summarize_findings(text_findings),
                "findings": text_findings,
            }
        if policy:
            state["policy"] = policy
        if args.confirm_pair:
            state["pair_confirmed"] = True
        if args.confidential:
            session_policy.check_permissions(staged)
            state["confidential"] = True
            (staged / ".confidential").touch(mode=0o600)
            (staged / ".gitignore").write_text("*\n")
        if args.contracts:
            state["contracts"] = True
        if args.rigorous or args.confidential or args.contracts:
            state["rigorous"] = True
        # The initial state is staged atomically. ReviewLog fills empty collections on load.
        data = dict(conference=conf, review_outline=dict(conference=conf), audit=state)
        if args.pilot:
            if venue_policy.declaration(args.permit)!=policy:
                raise ValueError("Permission changed")
            session_store.create(staged,args.permit,policy,data)
        else:
            with (staged / STATE_FILE).open("x", encoding="utf-8") as stream:
                if hasattr(os, "fchmod"):
                    os.fchmod(stream.fileno(), 0o600)
                json.dump(data, stream, separators=(",", ":"), ensure_ascii=False)
        backup = None
        if root.exists() and any(root.iterdir()):
            backup = Path(tempfile.mkdtemp(prefix=root.name + ".previous-", dir=root.parent)) / "session"
            root.rename(backup)
        if args.confidential or args.pilot:
            session_policy.check_parent(root)
        try:
            staged.replace(root)
        except OSError:
            if backup:
                backup.rename(root)
            raise
        if backup:
            print(f"Previous session archived privately at {backup}")
    if state.get("textless_pages"):
        print("Pages without extractable text, verify visually:", *state["textless_pages"])
    print(f"{len(text.splitlines())} source lines, {len(state['pages'])} indexed pages")

    print(f"Output directory → {output_dir}")
    print(f"Paper saved → {os.path.join(output_dir, PAPER_FILE)} ({len(text)} chars)")
    print(f"ReviewLog initialized → {os.path.join(output_dir, session_store.DB if args.pilot else STATE_FILE)}")
    if conf == "unscored":
        print("No official score. Use decision --abstain.")
    elif conf in journals.JOURNALS:
        journals.describe(conf)
    else:
        scale = CONFERENCE_SCALES[conf]
        print(f"Conference: {scale['name']}  (score scale: {scale['scores']})")
    print(f"\nRead {os.path.join(output_dir, PAPER_FILE)} with your Read tool to begin reviewing.")


def cmd_add_claim(args):
    output_dir = get_output_dir(args)
    log = load_log(output_dir)
    issues = split_list(args.issues) if args.issues else None
    claim_id = log.add_claim(
        text=args.text,
        section=args.section,
        claim_type=args.claim_type,
        issues=issues,
    )
    if claim_id is None:
        print("Skipped: duplicate claim.")
    else:
        save_log(log, output_dir)
        claim = log.get_claim(claim_id)
        print(f"Added {claim_id}" if log.audit.get("confidential") else f"Added {claim_id}: {claim.to_prompt_str()}")


def cmd_add_question(args):
    output_dir = get_output_dir(args)
    log = load_log(output_dir)
    related = split_list(args.related_claims) if args.related_claims else None
    question_id = log.add_question(
        question=args.text,
        source_section=args.section,
        question_type=args.type or "clarification",
        related_claims=related,
    )
    if question_id is None:
        print("Skipped: duplicate question.")
    else:
        save_log(log, output_dir)
        q = log.get_question(question_id)
        print(f"Added {question_id}" if log.audit.get("confidential") else f"Added {question_id}: {q.to_prompt_str()}")


def cmd_add_note(args):
    output_dir = get_output_dir(args)
    log = load_log(output_dir)
    tag = split_list(args.tag) if args.tag else None
    note_id = log.add_note(
        text=args.text,
        section=args.section,
        tag=tag,
    )
    if note_id is None:
        print("Skipped: duplicate note.")
    else:
        save_log(log, output_dir)
        note = log.get_note(note_id)
        print(f"Added {note_id}" if log.audit.get("confidential") else f"Added {note_id}: {note.to_prompt_str()}")


def cmd_update_claim(args):
    output_dir = get_output_dir(args)
    log = load_log(output_dir)
    cross_refs = split_list(args.cross_refs) if args.cross_refs else None
    ok = log.update_claim_status(
        claim_id=args.id,
        status=args.status,
        reason=args.reason,
        cross_refs=cross_refs,
    )
    if not ok:
        print(f"Error: claim {args.id} not found.", file=sys.stderr)
        sys.exit(1)
    save_log(log, output_dir)
    claim = log.get_claim(args.id)
    print(f"Updated {args.id}" if log.audit.get("confidential") else f"Updated {args.id}: {claim.to_prompt_str(detailed=True)}")


def cmd_resolve_question(args):
    output_dir = get_output_dir(args)
    log = load_log(output_dir)
    sections = split_list(args.sections) if args.sections else []
    ok = log.resolve_question(
        question_id=args.id,
        answer=args.answer,
        answer_sections=sections,
        status=args.status or "resolved",
    )
    if not ok:
        print(f"Error: question {args.id} not found.", file=sys.stderr)
        sys.exit(1)
    save_log(log, output_dir)
    q = log.get_question(args.id)
    print(f"Resolved {args.id}" if log.audit.get("confidential") else f"Resolved {args.id}: {q.to_prompt_str(detailed=True)}")


def cmd_outline(args):
    output_dir = get_output_dir(args)
    log = load_log(output_dir)
    section = args.section

    if section == "overall_score":
        if log.conference in journals.JOURNALS:
            raise ValueError("Journal reviews use decision --recommendation instead of overall_score")
        raw = float(args.content)
        score = int(raw) if raw == int(raw) else raw
        try:
            log.update_outline(section="overall_score", content=score)
        except ValueError as e:
            print(f"Error: {e}", file=sys.stderr)
            sys.exit(1)
        save_log(log, output_dir)
        print(f"Set overall_score: {format_score_with_scale(score, log.conference)}")
        return

    if section == "summary":
        if log._session:
            log.audit["summary_claims"] = split_list(args.claims) if args.claims else []
        log.update_outline(section="summary", content=args.content)
        save_log(log, output_dir)
        print("Summary saved" if log.audit.get("confidential") else f"Set summary: {args.content[:80]}...")
        return

    # strengths, weaknesses, questions — require evidence tags
    claims = split_list(args.claims) if args.claims else []
    questions = split_list(args.questions) if args.questions else []
    notes = split_list(args.notes) if args.notes else []

    try:
        result = log.update_outline(
            section=section,
            content=args.content,
            related_claims=claims,
            related_questions=questions,
            related_notes=notes,
        )
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    if result == "duplicate_skipped":
        print("Skipped: duplicate outline item.")
    else:
        audit.issue_ids(log)
        if section == "weaknesses":
            log.audit.pop("no_weakness", None)
        save_log(log, output_dir)
        items = getattr(log.review_outline, section)
        latest = items[-1]
        print(f"Added {section}" if log.audit.get("confidential") else f"Added {section}: {latest.to_prompt_str()}")


def cmd_set_conference(args):
    output_dir = get_output_dir(args)
    log = load_log(output_dir)
    conf = args.conference

    changed = log.conference != conf
    log.conference = conf
    log.review_outline.conference = conf

    if changed:
        log.review_outline.overall_score = None
        log.audit.pop("decision", None)
        log.audit.pop("journal", None)
        print("Previous rating and venue findings cleared. Reassess for the selected venue.")

    save_log(log, output_dir)
    if conf in journals.JOURNALS:
        journals.describe(conf)
        return
    scale = CONFERENCE_SCALES[conf]
    print(f"Conference set to: {scale['name']}")
    print(f"Score scale: {scale['scores']}")
    for score_val, label in sorted(scale["labels"].items(), reverse=True):
        print(f"  {score_val}: {label}")


def cmd_show(args):
    output_dir = get_output_dir(args)
    log = load_log(output_dir)
    if log.conference in journals.JOURNALS:
        journals.describe(log.conference)
        for name, item in log.audit.get("journal", {}).items():
            print(name, item["points"], item["finding"])
    print(log.build_context(detailed=args.detailed))


def _atomic_write_text(root, target, text):
    temporary = None
    try:
        with tempfile.NamedTemporaryFile("w", dir=root, delete=False, encoding="utf-8") as stream:
            temporary = stream.name
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
        temporary = None
    finally:
        if temporary is not None:
            Path(temporary).unlink(missing_ok=True)


def write_review(log, output_dir, filename, include_evidence):
    if log.audit.get("confidential"):
        include_evidence = False

    if (Path(filename).name != filename or not filename.endswith(".md")
            or filename in (PAPER_FILE, STEPS_MD) or session_policy.reserved_name(filename)):
        raise ValueError("Use a separate Markdown filename in the session directory")
    root = Path(output_dir)
    target = root / filename
    if target.is_symlink():
        raise ValueError("Cannot export through a symlink")
    if log._session or log.audit.get("contracts"):
        import review_scope
        from hashlib import sha256
        text = review_scope.draft(log, root, format_review, include_evidence)
        proof = log.audit.get("proofread", {})
        if (not review_scope.verified(log) or proof["evidence"] != include_evidence
                or proof["draft_digest"] != sha256(text.encode()).hexdigest()):
            raise ValueError("Verify report sentences with proofread for this export variant")
        if log._session:
            log._export = session_store.publish(root, log, filename, text)
            try:
                audit.trim_cache(log, root)
            except (OSError, ValueError) as exc:
                print(f"Warning: page preview cleanup failed: {exc}", file=sys.stderr)
            return text
    else:
        appendix = audit.report(log, root, include_evidence)
        text = format_review(log, include_evidence=include_evidence) + appendix
    _atomic_write_text(root, target, text)
    if filename not in log.audit["exports"]:
        log.audit["exports"].append(filename)
        save_log(log, output_dir)
    audit.trim_cache(log, root)
    return text


def cmd_export(args):
    output_dir = get_output_dir(args)
    log = load_log(output_dir)
    filename = args.output or REVIEW_FILE
    write_review(log, output_dir, filename, not args.no_evidence)
    out_path = Path(output_dir) / (log._export or filename)
    print(f"Review exported → {out_path}")


def _append_step_jsonl(root, path, rec):
    root = Path(root)
    path = Path(path)
    if path.is_symlink() or path.resolve().parent != root.resolve():
        raise ValueError("Use a regular file directly inside the session directory")
    if path.exists():
        session_policy.check_file(root, path)
    flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    fd = os.open(path, flags, 0o600)
    try:
        info = os.fstat(fd)
        if not S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("Use a regular file directly inside the session directory")
        data = (json.dumps(rec, ensure_ascii=False) + "\n").encode()
        while data:
            data = data[os.write(fd, data):]
    finally:
        os.close(fd)


def cmd_step(args):
    """Append one investigation step to the trajectory record."""
    output_dir = get_output_dir(args)
    root = Path(output_dir)
    log=load_log(output_dir)
    audit.source(log, root)
    for field in (args.target, args.why, args.action, args.found):
        audit.required(field)
    path = root / STEPS_FILE

    n = 0
    if log._session:
        n=len(log._steps)
    elif path.exists() or path.is_symlink():
        session_policy.check_file(root, path)
        with open(path, encoding="utf-8") as f:
            n = sum(1 for line in f if line.strip())

    rec = {
        "step": n + 1,
        "target": args.target,
        "why": args.why,
        "action": args.action,
        "found": args.found,
        "ops": split_ops(args.ops),
    }
    if log._session:
        if args.operation_id is not None:
            token = args.operation_id
            if not token.isascii() or not token.isprintable() or not token.strip() or token != token.strip() or len(token) > 128:
                raise ValueError("Use a short nonempty operation ID")
            operations = getattr(log, "_step_operations", None)
            if not isinstance(operations, dict):
                operations = dict(log.audit.get("step_operations") or {})
                log._step_operations = operations
            signature = venue_policy.digest({k:v for k,v in rec.items() if k != "step"})
            if token in operations:
                prev = operations[token]
                if prev["digest"] != signature:
                    raise ValueError("Conflicting operation ID")
                print(f"Step {prev['step']} recorded")
                return
            operations[token] = dict(step=n+1, digest=signature)
        session_store.commit(root,log,step=rec)
        print(f"Step {n+1} recorded")
        return
    _append_step_jsonl(root, path, rec)
    print(f"Step {rec['step']} recorded → {path}")


def render_steps(output_dir: str, steps=None) -> str | None:
    """Render steps.jsonl (or supplied pilot steps) as markdown."""
    root = Path(output_dir)
    path = root / STEPS_FILE
    if steps is None:
        if path.is_symlink() or (path.exists() and not path.is_file()):
            session_policy.check_file(root, path)
        if not path.exists():
            return None
        session_policy.check_file(root, path)
        with open(path, encoding="utf-8") as f:
            steps = [json.loads(line) for line in f if line.strip()]
    if not steps:
        return None

    parts = [
        "# Investigation steps",
        "",
        "Each step records which log entries it targeted, why they were picked at that moment, "
        "what was read or computed, and the log operations that resulted. The reading order is "
        "driven by the log — unsettled claims and open questions decide where to read next.",
        "",
        f"**{len(steps)} steps.**",
        "",
        "---",
        "",
    ]
    for s in steps:
        parts += [
            f"## Step {s['step']} — {s['target']}",
            "",
            f"**Why now.** {s['why']}",
            "",
            f"**Action.** {s['action']}",
            "",
            f"**Found.** {s['found']}",
            "",
        ]
        if s.get("ops"):
            parts += ["**Log operations.**", ""] + [f"- `{o}`" for o in s["ops"]] + [""]
        parts += ["---", ""]

    out_path = root / STEPS_MD
    if out_path.is_symlink() or (
        out_path.exists() and (not out_path.is_file() or out_path.stat().st_nlink != 1)
    ):
        raise ValueError("Use a regular file directly inside the session directory")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile("w", dir=root, delete=False, encoding="utf-8") as stream:
            temporary = stream.name
            stream.write("\n".join(parts))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, out_path)
        temporary = None
    finally:
        if temporary is not None:
            Path(temporary).unlink(missing_ok=True)
    return str(out_path)


def cmd_finalize(args):
    """Export review.md, print the review content, and show the output folder."""
    output_dir = get_output_dir(args)
    log = load_log(output_dir)

    review_text = write_review(log, output_dir, REVIEW_FILE, not args.no_evidence)

    # Print the review content
    if not log.audit.get("confidential"):
        print(review_text)

    if log._session:
        steps_path = None if log.audit.get("confidential") else render_steps(output_dir, log._steps)
        print(f"Review exported → {log._export}")
        if steps_path:
            print(f"Output folder: {output_dir}")
            print(f"  {STEPS_MD}        — investigation steps (rendered from SQLite steps)")
        return
    # Render the trajectory, if any steps were recorded
    steps_path = None if log.audit.get("confidential") else render_steps(output_dir)

    # Print output folder summary
    print("---")
    print(f"Output folder: {output_dir}")
    print(f"  {PAPER_FILE}         — converted paper")
    print(f"  {STATE_FILE}   — investigation log (claims, questions, notes)")
    print(f"  {REVIEW_FILE}        — final review")
    if steps_path:
        print(f"  {STEPS_MD}        — investigation steps (rendered from {STEPS_FILE})")


PRIVATE_WRITES = {"adjudicate", "profile", "dossier", "add_claim", "add_question", "add_note", "update_claim", "resolve_question",
                  "step", "outline", "verify", "visual", "display", "panel_read", "math", "journal_check", "decision",
                  "remove", "science", "literature", "screen_exclude", "no_weakness", "host_plan", "host_review", "set_journal", "set_conference"}
PROSE_WRITES = {"add_claim", "add_question", "add_note", "update_claim", "resolve_question",
                "step", "outline", "verify", "visual", "display", "panel_read", "math",
                "journal_check", "decision", "literature", "screen_exclude", "no_weakness"}


def private_write(parser, session):
    """Run a single structured write without exposing values in process arguments or diagnostics."""
    try:
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            log = load_log(session)
            if not log.audit.get("confidential"):
                raise ValueError("Use private writes only in a confidential session")
            fields = json.load(sys.stdin)
            if (not isinstance(fields, list) or not fields or not all(isinstance(v, str) for v in fields)
                    or fields[0] not in PRIVATE_WRITES):
                raise ValueError("Invalid private operation")
            parsed = parser.parse_args(["--dir", session, *fields])
            if parsed.dir != session or parsed.command != fields[0]:
                raise ValueError("Invalid session")
            if parsed.command == "literature":
                local_keys = {
                    "command", "dir", "claim", "comparison", "unavailable", "query",
                    "passage", "source_file", "published", "as_of", "relation", "standing",
                }
                external = any(
                    getattr(parsed, key, None) not in (None, False)
                    for key in ("url", "doi", "arxiv", "crossref", "crossref_file",
                                "datacite_file", "authors", "version", "retrieved",
                                "volume", "issue", "pages", "article_number", "journal")
                )
                if parsed.source_file is not None:
                    if parsed.unavailable is not None or external or any(
                        value not in (None, False)
                        for key, value in vars(parsed).items()
                        if key not in local_keys
                    ):
                        raise ValueError("Invalid local literature receipt")
                    required = (
                        parsed.query, parsed.passage, parsed.published, parsed.as_of,
                        parsed.relation, parsed.standing,
                    )
                    if any(
                        value is None or (isinstance(value, str) and not value.strip())
                        for value in required
                    ):
                        raise ValueError("Incomplete local literature receipt")
                    if not parsed.source_file.is_absolute():
                        candidate = Path(session) / parsed.source_file
                        if candidate.exists() or candidate.is_symlink():
                            parsed.source_file = candidate
                    session_policy.check_file(Path(session), parsed.source_file)
                elif any(
                    value is not None and value is not False
                    for key, value in vars(parsed).items()
                    if key not in {"command", "dir", "claim", "comparison", "unavailable"}
                ):
                    raise ValueError("Only a local limitation is allowed")
            parsed._private_write = True
            dispatch(parser, parsed)
    except (Exception, SystemExit):
        parser.error("Private write rejected. Check the command, evidence and session state.")
    print("Private write completed")


def main():
    parser = argparse.ArgumentParser(
        description="Veridex — scientific peer review and evidence verification"
    )
    parser.add_argument("--dir", help="Output directory (auto-detected if omitted)")
    parser.add_argument("--version", action="version", version="Veridex 0.1.7")
    sub = parser.add_subparsers(dest="command", required=True)


    p = sub.add_parser("benchmark", help="Score alert probabilities on held-out papers")
    p.add_argument("--input", type=Path, required=True)
    p.add_argument("--calibration", type=Path)
    p.add_argument("--cloud-report",type=Path,help="Use imported public cloud scores with separate labels")
    p.add_argument("--baseline", type=Path,help="Paired prior scores on the same cases")
    p.add_argument("--threshold", type=float, default=.5)
    p.add_argument("--backend", choices=("sqlite","duckdb"), default="sqlite")

    p = sub.add_parser("reason_batch", help="Audit local evidence, results and claim consistency")
    screening=p.add_mutually_exclusive_group()
    screening.add_argument("--screen",action="store_true",help="Compact Codex Astra screening for a text batch")
    screening.add_argument("--paired-screen",action="store_true",help="Full text recovery and blinded Astra counter-review")
    import astra_review
    astra_review.options(p)
    p.add_argument("--input", type=Path, required=True)
    p.add_argument("--device", choices=("cpu","cuda"), default="cpu")
    # init
    p = sub.add_parser("init", help="Convert paper and create output directory")
    p.add_argument("paper", help="Path to paper file (.pdf, .tex, .md) or directory containing main.tex")
    p.add_argument("--pdf", help="Matching compiled PDF for a text or LaTeX manuscript")
    p.add_argument("--confirm-pair", action="store_true", help="I checked the paired text and PDF against each other")
    p.add_argument("--pilot",action="store_true")
    p.add_argument("--permit",type=Path)
    p.add_argument("--policy", type=Path, help="Content-free JSON authorization declaration")
    p.add_argument("--assigned", action="store_true", help="Assigned review is blocked until independent venue clearance")
    p.add_argument("--confidential", action="store_true", help="Block skill uploads, search and demo use. Require a host evidence pass.")
    p.add_argument("--contracts", action="store_true", help="Require an evidence contract per claim and host review")
    p.add_argument("--rigorous", action="store_true", help="Require host verification of the evidence and summary")
    p.add_argument("--layout", action="store_true", help="Use geometrically sorted PDF text")
    p.add_argument("--allow-search", action="store_true", help="Record permitted external literature checks")
    p.add_argument("--force", action="store_true", help="Overwrite existing state")
    venue = p.add_mutually_exclusive_group()
    venue.add_argument("--journal", type=journals.journal_id, help="Journal code or full name")
    venue.add_argument("--conference",
                    choices=list(CONFERENCE_SCALES.keys()),
                    help=f"Conference rating scale (default: {DEFAULT_CONFERENCE})")

    # Avoid registering every review operation on the common initialization path.
    offset = 3 if sys.argv[1:2] == ["--dir"] else 1
    if sys.argv[offset:offset+1] == ["init"]:
        dispatch(parser, parser.parse_args())
        return
    import pilot_cli as pilot
    pilot.commands(sub)
    audit.commands(sub)
    sub.add_parser("private", help="Read one confidential write as a JSON argument array from stdin")
    # add_claim
    p = sub.add_parser("add_claim", help="Add a claim")
    p.add_argument("--text", required=True, help="The author's assertion")
    p.add_argument("--section", required=True, help="Paper section (e.g. §Abstract)")
    p.add_argument("--claim_type", required=True, help="Type: empirical, novelty, scope, etc.")
    p.add_argument("--issues", help="Comma-separated issues to flag")

    # add_question
    p = sub.add_parser("add_question", help="Add a question")
    p.add_argument("--text", required=True, help="The question to investigate")
    p.add_argument("--section", required=True, help="Section where question arose")
    p.add_argument("--type", help="Question type (default: clarification)")
    p.add_argument("--related_claims", help="Comma-separated related claim IDs")

    # add_note
    p = sub.add_parser("add_note", help="Add a note")
    p.add_argument("--text", required=True, help="Your observation")
    p.add_argument("--section", required=True, help="Relevant section")
    p.add_argument("--tag", help="Comma-separated tags")

    # update_claim
    p = sub.add_parser("update_claim", help="Update a claim's status")
    p.add_argument("--id", required=True, help="Claim ID (e.g. C1)")
    p.add_argument("--status", required=True, choices=["supported", "weak", "invalid"])
    p.add_argument("--reason", required=True, help="Reasoning with specific evidence")
    p.add_argument("--cross_refs", help="Comma-separated sections providing evidence")

    # resolve_question
    p = sub.add_parser("resolve_question", help="Resolve a question")
    p.add_argument("--id", required=True, help="Question ID (e.g. Q1)")
    p.add_argument("--answer", required=True, help="What you found")
    p.add_argument("--sections", help="Comma-separated sections where answer was found")
    p.add_argument("--status", choices=["resolved", "partially_answered"], help="Default: resolved")

    # outline
    p = sub.add_parser("outline", help="Add to the review outline")
    p.add_argument("--section", required=True,
                    choices=["summary", "strengths", "weaknesses", "questions", "overall_score"])
    p.add_argument("--content", required=True, help="The text content (or score for overall_score)")
    p.add_argument("--claims", help="Comma-separated claim IDs (required for strengths/weaknesses/questions)")
    p.add_argument("--questions", help="Comma-separated question IDs")
    p.add_argument("--notes", help="Comma-separated note IDs")

    p = sub.add_parser("journals", help="List journals or show one review profile")
    p.add_argument("journal", nargs="?", type=journals.journal_id)
    p = sub.add_parser("set_journal", help="Change journal and clear the previous assessment")
    p.add_argument("conference", metavar="JOURNAL", type=journals.journal_id)

    # set_conference
    p = sub.add_parser("set_conference", help="Change the conference rating scale")
    p.add_argument("conference", choices=list(CONFERENCE_SCALES.keys()),
                    help="Conference rating scale to use")

    # step
    p = sub.add_parser("step", help="Record one investigation step in the trajectory")
    p.add_argument("--target", required=True, help="Which log entries / what is being investigated")
    p.add_argument("--why", required=True, help="Why this target was picked now")
    p.add_argument("--action", required=True, help="What was read, searched, or computed")
    p.add_argument("--found", required=True, help="Evidence found")
    p.add_argument("--operation-id", help="Stable step request ID for pilot retries")
    p.add_argument("--ops", help="Semicolon-separated log operations produced (e.g. 'add_claim C1; update_claim C2=weak')")

    # show
    p = sub.add_parser("show", help="Print current log state")
    p.add_argument("--detailed", action="store_true", help="Show full details")

    # export
    p = sub.add_parser("export", help="Export the review outline as a clean markdown file")
    p.add_argument("--output", help=f"Output file path (default: {REVIEW_FILE})")
    p.add_argument("--no-evidence", action="store_true",
                    help="Omit evidence links and the Evidence appendix")

    # finalize
    p = sub.add_parser("finalize", help="Export review, print content, and show output folder")
    p.add_argument("--no-evidence", action="store_true",
                    help="Omit evidence links and the Evidence appendix")

    for name in PRIVATE_WRITES.union({"inventory","reopen","handoff","proofread"}) - {"host_plan","host_review","set_journal","set_conference"}:
        if name in sub.choices:
            sub.choices[name].add_argument("--mutation-id", help="Stable pilot write identity")
            sub.choices[name].add_argument("--expected-revision", type=int)
    args = parser.parse_args()
    dispatch(parser, args)


def dispatch(parser, args):
    if getattr(args,"mutation_id",None) is None and getattr(args,"expected_revision",None) is None:
        return _dispatch(parser,args)
    try:
        if args.command == "proofread" and args.output:
            raise ValueError("Mutation IDs apply only to proofread replies")
        root = Path(args.dir).absolute() if args.dir else None
        if root is not None:
            import pilot_cli
            pilot_cli.guard(root, args)
        with session_store.request(root,args) as prior:
            if prior is None:
                return _dispatch(parser,args)
            print(json.dumps({"committed_revision":prior}))
    except session_store.Replayed as done:
        print(json.dumps({"committed_revision":done.args[0]}))
    except (ValueError,OSError,sqlite3.Error) as exc:
        parser.error(str(exc))


def _confidential_entry(args):
    """Enforce private stdin writes for pilot confidential sessions; warn on legacy ones."""
    if getattr(args, "_private_write", False):
        return
    if args.command not in PROSE_WRITES:
        return
    if args.command == "visual" and not (
        getattr(args, "status", None) or getattr(args, "finding", None)
    ):
        return
    if not getattr(args, "dir", None):
        return
    root = Path(args.dir).absolute()
    if not (session_store.pilot(root) or (root / STATE_FILE).exists() or (root / STATE_FILE).is_symlink()):
        return
    try:
        log = load_log(str(root))
    except (ValueError, OSError, SystemExit):
        return
    if not log.audit.get("confidential"):
        return
    if log._session:
        raise ValueError("Confidential pilot writes require the private stdin wrapper")
    if _STRICT_ENTRY:
        raise ValueError("Confidential writes require the private stdin wrapper")
    print(
        "Warning: confidential sessions should pass manuscript prose through the "
        "private stdin wrapper.",
        file=sys.stderr,
    )


def _dispatch(parser, args):
    commands = {
        "init": cmd_init,
        "add_claim": cmd_add_claim,
        "add_question": cmd_add_question,
        "add_note": cmd_add_note,
        "update_claim": cmd_update_claim,
        "resolve_question": cmd_resolve_question,
        "outline": cmd_outline,
        "journals": journals.display,
        "set_journal": cmd_set_conference,
        "set_conference": cmd_set_conference,
        "step": cmd_step,
        "show": cmd_show,
        "export": cmd_export,
        "finalize": cmd_finalize,
    }
    try:
        import pilot_cli as pilot
        if args.command=="preflight":
            print(json.dumps(venue_policy.preview(venue_policy.declaration(args.permit))))
            return
        if args.dir:
            pilot.guard(Path(args.dir).absolute(),args)
        _confidential_entry(args)
        if args.command in ("host_plan", "proofread", "reserve") and getattr(args, "output", None):
            if session_policy.reserved_name(Path(args.output).name):
                raise ValueError("Reserved session filename")
        if args.command == "proofread" and not session_store.pilot(Path(get_output_dir(args))):
            import review_scope
            root = Path(get_output_dir(args))
            log = load_log(str(root))
            if not log.audit.get("contracts"):
                raise ValueError("Proofreading requires a contract review")
            print(json.dumps(review_scope.check_report(log, root, args, format_review, save_log)))
            return
        if args.command in pilot.COMMANDS:
            print(json.dumps(pilot.run(args,Path(get_output_dir(args)),load_log,format_review)))
            return
        if any(getattr(args,key,None) for key in ("model","embed","rerank","nli","ocr")):
            raise ValueError("Local models are disabled. Use reason --cloud and the active cloud model.")
        if args.command == "private":
            private_write(parser, get_output_dir(args))
        elif args.command == "benchmark":
            from calibration import benchmark
            print(json.dumps(benchmark(args.input, args.calibration, args.threshold, args.backend, args.baseline, args.cloud_report)))
        elif args.command == "reason_batch":
            from astra_review import dispatch
            with args.input.open(encoding="utf-8") as stream:
                from cloud_batch import decode
                docs=[decode(line) for line in stream]
                if any(any(k.startswith("_") for k in doc) for doc in docs if isinstance(doc,dict)):
                    raise ValueError("Session PDF metadata is reserved")
                result=dispatch(docs,args)
            print(json.dumps(result,ensure_ascii=False))
        elif args.command == "semantic_batch":
            from semantic import evaluate
            with args.input.open(encoding="utf-8") as stream:
                try:
                    result=evaluate((json.loads(line) for line in stream),args.limit,args.model,args.device,args.strategy)
                except json.JSONDecodeError as exc:
                    raise ValueError("Invalid semantic input JSON") from exc
            print(json.dumps(result,ensure_ascii=False))
        elif args.command == "second_pass":
            root = Path(get_output_dir(args))
            log = load_log(str(root))
            if log.audit.get("confidential") or (root / ".confidential").exists():
                parser.error("Confidential sessions cannot upload manuscript content")
            if "policy" in log.audit and "upload" not in log.audit["policy"]["actions"]:
                parser.error("Session policy does not authorize upload")
            try:
                from openai import OpenAI, OpenAIError
            except ImportError:
                parser.error("Install openai>=2.14 for optional second_pass")
            from second_pass import inspect
            try:
                with OpenAI(base_url="https://api.openai.com/v1") as client:
                    inspect(log, root, client, lambda: save_log(log, str(root)), adaptive=args.adaptive)
            except OpenAIError as exc:
                parser.error(f"OpenAI request failed ({type(exc).__name__}). Check credentials and access.")
        elif args.command in commands:
            commands[args.command](args)
        else:
            root = Path(get_output_dir(args))
            log = load_log(str(root))
            if args.command == "panel_read":
                page = str(args.page)
                label = args.label.strip() if isinstance(args.label, str) else ""
                if page not in log.audit.get("pages", {}):
                    raise ValueError("Unknown page")
                if label not in log.audit.get("displays", {}).get(page, {}):
                    raise ValueError("Unknown display label. Record the display before a panel read.")
            if audit.run(log, root, args):
                save_log(log, str(root))
    except (ValueError, OSError, RuntimeError, sqlite3.Error) as exc:
        parser.error(str(exc))


def entrypoint():
    global _STRICT_ENTRY
    _STRICT_ENTRY = True
    os.umask(0o077)
    main()


if __name__ == "__main__":
    entrypoint()
