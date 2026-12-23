import json
import pytest
from types import SimpleNamespace
from test_session_store import permit, pilot
from test_review_skill import session, cli
from test_review_queue import prepare, timing_support
import audit, discovery, science


def test_discovery_resolution_and_fresh_reader(session, tmp_path):
    root, run = session
    root.rename(tmp_path / "old")
    grant = permit(
        tmp_path,
        actions=["review", "export", "delegate"],
        capabilities=["cloud", "protected-local", "fresh-context", "blind-review"],
    )
    run(
        f"init {tmp_path}/source.md --contracts --pilot --conference icml --permit {grant}"
    )
    run(f"reserve --output {root}/early.json", "Complete discovery")
    run(f"reserve --role discovery --budget 0 --output {root}/blind.json")
    packet = json.loads((root / "blind.json").read_text())
    assert set(packet["tasks"]) == {"read/1"}
    assert packet["key"]["exposure"] == "fresh-context"
    answer = dict(
        status="supported",
        finding="The baseline is explicit",
        candidates=[
            dict(
                kind="strength",
                line=2,
                quote="false quote",
                observation="100 ms",
                impact="permits recalculation",
            )
        ],
    )

    def stage(key, rows, error=None):
        (root / "batch.json").write_text(
            json.dumps(dict(key=key, answers=rows, reader="reader1"))
        )
        return run(f"handoff stage {key['attempt']} --reply {root}/batch.json", error)

    stage(packet["key"], {"read/1": answer}, "exact discovery evidence")
    answer["candidates"][0]["quote"] = "Baseline 100 ms"
    stage(packet["key"], {"read/1": answer})
    key, rows = prepare(session)
    task = "resolve/read/1/1"
    assert task in rows
    stage(key, rows, "Resolve the discovered")
    rows[task]["resolution"] = dict(
        outcome="retain",
        point="W1",
        reason="baseline explicit",
        alternative="different workload",
        line=2,
        quote="Baseline 100 ms",
    )
    stage(key, rows, "corresponding report point")
    rows[task]["resolution"]["point"] = "S1"
    stage(key, rows)
    run('decision --abstain --confidence low --reason "Limited scope"')
    run(f"proofread --output {root}/check.json")
    plan = json.loads((root / "check.json").read_text())
    assert "scope/1" in plan["statements"] and plan["anchors"]["S1/C1"]["line"] == 2
    checks = {
        k: dict(
            supported=True,
            references=["S1/C1"],
            reason="Explicit report",
            countercheck="Workload limited to this run",
        )
        for k in plan["statements"]
    }
    timing_support(plan, checks)
    reply = root / "proof.json"
    reply.write_text(json.dumps(dict(plan=plan, checks=checks)))
    run(f"proofread --reply {reply}", "fresh reader")
    reply.write_text(
        json.dumps(
            dict(
                plan=plan,
                checks=checks,
                reader=dict(id="reader2", host="codex", model="fixture", fresh=True),
            )
        )
    )
    run(f"proofread --reply {reply}")
    run("finalize")
    run("reopen")
    run(f"reserve --output {root}/again.json", "Complete discovery")


def test_discovery_permission_and_visual(pilot):
    root, run = pilot
    run(f"reserve --role discovery --output {root}/blind.json", "not authorized")
    candidate = dict(
        kind="concern", observation="unclear legend", impact="direction ambiguous"
    )
    row = dict(status="issue", candidates=[candidate])
    with pytest.raises(ValueError, match="region"):
        discovery.validate("page/1", {}, row)
    candidate["region"] = "upper right"
    discovery.validate("page/1", {}, row)


def test_cutoff_separation():
    row = dict(
        url="https://example.org",
        doi="10.1234/x",
        sha256="abc", author_match="matched",
        locations=[1],
        standing="current",
        published="2024-02-01",
        cutoff="2024-06-01",
        retrieved="2025-01-01",
    )
    log = SimpleNamespace(
        claims=[SimpleNamespace(type="method", id="C1", text="First study")],
        audit=dict(
            literature={
                "C1": [
                    row,
                    dict(row, published="2024-11-01"),
                    dict(row, standing="unknown"),
                    dict(row, superseded=True),
                ]
            }
        ),
    )
    result = discovery.literature(log)["C1"]
    assert [result[k][0]["index"] for k in ("prior", "later", "unverified")] == [
        1,
        2,
        3,
    ]


def test_stratified_sensitivity(tmp_path):
    lines = ["Observed proportions", "Site A 1/2", "Site B 8/8"]
    rec = dict(
        kind="stratified",
        id="rates",
        metric="success",
        inference_unit="site",
        assumptions="Distinct sites",
        line=1,
        quote=lines[0],
        groups=[
            dict(name="Site A", x=1, n=2, line=2, quote=lines[1]),
            dict(name="Site B", x=8, n=8, line=3, quote=lines[2]),
        ],
    )
    p = tmp_path / "check.json"
    p.write_text(json.dumps(rec))
    _, row = science.record(p, lines, audit.quoted_span)
    assert (
        row["sensitivity"]["observation_weighted"] == "9/10"
        and row["sensitivity"]["group_weighted"] == "3/4"
    )
    rec["groups"][1]["n"] = 9
    p.write_text(json.dumps(rec))
    with pytest.raises(ValueError, match="distinct group"):
        science.record(p, lines, audit.quoted_span)


def test_reopen_after_references():
    from triage import counters

    hits = counters(
        "The paper lacks ablation",
        ["References", "Ablation techniques", "Appendix B", "Ablation results"],
    )
    assert [item["line"] for item in hits] == [4]


@pytest.mark.parametrize("client", ["codex", "claude-code", "opencode"])
def test_host_bound_discovery(session, tmp_path, client):
    root, run = session
    root.rename(tmp_path / "old")
    grant = permit(
        tmp_path,
        host=client,
        actions=["review", "delegate"],
        capabilities=["cloud", "protected-local", "fresh-context"],
    )
    run(
        f"init {tmp_path}/source.md --contracts --pilot --conference icml --permit {grant}"
    )
    run(f"reserve --role discovery --output {root}/blind.json")
    task = json.loads((root / "blind.json").read_text())
    assert task["key"]["host"] == client
    reply = root / "reply.json"
    task["key"]["host"] = "other"
    reply.write_text(
        json.dumps(
            dict(
                key=task["key"],
                reader="reader",
                answers={
                    "read/1": dict(
                        status="supported", finding="Scope check", candidates=[]
                    )
                },
            )
        )
    )
    run(f"handoff stage {task['key']['attempt']} --reply {reply}", "identity mismatch")
