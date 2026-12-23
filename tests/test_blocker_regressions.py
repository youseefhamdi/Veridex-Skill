"""Offline acceptance checks for the release blockers."""
from datetime import date, timedelta
from pathlib import Path
import subprocess
import sys

import pymupdf
import pytest
from test_review_skill import session, cli
import assigned_policy
import pdf_guard


def pdf(**kwargs):
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((60, 60), "Visible equation 1 + 1 = 2")
        if kwargs:
            page.insert_text((60, 110), "HIDDEN_FIXTURE", **kwargs)
        return doc.tobytes()


@pytest.mark.parametrize("style", [
    {"fontsize": 4, "color": (1, 1, 1)}, {"fontsize": 1},
    {"render_mode": 3}, {"fill_opacity": .05},
])
def test_quarantine_before_session_write(session, tmp_path, style):
    root, run = session
    before = (root / "paper.md").read_bytes()
    source = tmp_path / "input.pdf"
    source.write_bytes(pdf(**style))
    message = run(f"init {source} --layout --force", "PDF quarantined")
    assert "page 1" in message and "HIDDEN_FIXTURE" not in message
    assert (root / "paper.md").read_bytes() == before


def test_layout_and_paired_pdf(session, tmp_path):
    root, run = session
    assert "1 + 1 = 2" in pdf_guard.parse(pdf(), "sorted")[0]
    paired = tmp_path / "paired.pdf"
    paired.write_bytes(pdf(fontsize=1))
    run(f"init {tmp_path}/source.md --pdf {paired} --confirm-pair --contracts --force", "PDF quarantined")
    assert "HIDDEN_FIXTURE" not in (root / "paper.md").read_text()


def test_pdf_worker_cannot_open_files_or_sockets():
    code = """import socket
from pdf_guard import restrict
restrict()
for action in (lambda: open('/etc/hosts'), socket.socket):
    try:
        action()
    except PermissionError:
        continue
    raise AssertionError('sandbox did not deny operation')
"""
    subprocess.run([sys.executable, "-B", "-c", code], cwd=Path(cli.__file__).parent, check=True)


def test_assigned_policy_needs_independent_current_action_coverage(monkeypatch):
    key = ("Example", "main", "2026", "research", "fixture")
    data = dict(zip(("venue","track","cycle","paper_type","provider"), key))
    data.update(role="assigned", rules="https://example.org/policy", actions=["review"])
    today = date.today()
    actions = frozenset({"review", "critique", "cloud", "recommendation"})
    for expiry, allowed in [(today - timedelta(days=1), actions), (today, actions - {"critique"})]:
        rule = assigned_policy.Rule(data["rules"], today - timedelta(days=2), expiry, allowed)
        monkeypatch.setitem(assigned_policy.RULES, key, rule)
        with pytest.raises(ValueError, match="Assigned review blocked"):
            assigned_policy.enforce(data)
    monkeypatch.setitem(assigned_policy.RULES, key, rule._replace(actions=actions))
    assigned_policy.enforce(data)
    for op in ["export", "delegate", "search", "upload"]:
        with pytest.raises(ValueError):
            assigned_policy.enforce(data, op)
