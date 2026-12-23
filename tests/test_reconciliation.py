"""Regression checks for offline manuscript screening and evidence reconciliation."""
import json
import pytest
from test_review_skill import session, cli, outline
from test_contracts import strict, submit
import screening
import research_checks
import reconciliation
import contracts


def test_scope_and_bias(session, tmp_path):
    root, run = session
    for sentence in ("We improve accuracy and reduce costs by 20%.",
                     "We improve accuracy but reduce costs by 20%.",
                     "准确率提高。成本降低了20%。"):
        paper = tmp_path/"source.md"
        paper.write_text(sentence+"\nReferences\nWe propose a novel method.")
        run(f"init {paper} --force --contracts")
        run('add_claim --text "Accuracy improves" --section Abstract --claim_type empirical')
        before = (root/"review_log.json").read_bytes()
        rows = json.loads(run("screen"))["candidates"]
        assert len(rows) == 2 and rows[1]["line"] == 1 and not rows[1]["possible_links"]
        assert before == (root/"review_log.json").read_bytes()
        assert json.loads(run("host_plan"))["tasks"]["synthesis"]["input"]["screening"]["candidates"] == rows


def test_latex():
    lines = r"""\documentclass{article}
% \ref{ghost}
\begin{verbatim}
\ref{ghost}
\end{verbatim}
\verb|\ref{ghost}|
\begin{figure}\label{fig:a}\end{figure}
\label{fig:a} \ref{fig:a} \ref{fig:gone} \TODO{result}
\begin{table}\caption{Times}\label{tab:t}\end{table}
\cref{tab:t,fig:a}""".splitlines()
    assert {r["issue"] for r in screening.lint(screening.clean(lines))} == {
        "missing caption","duplicate label fig:a","unresolved reference fig:gone","possible placeholder"}


def test_version_receipt(session,tmp_path):
    root, run = session
    run(f"init {tmp_path}/source.md --force --allow-search --contracts")
    outline(run)
    source = tmp_path/"source.txt"
    source.write_text("arXiv:2401.12345v3\nTesting only.")
    cmd = (f'literature C1 --query latency --url https://arxiv.org/abs/2401.12345v1 '
           f'--passage "Testing only." --source-file {source} --comparison narrower '
           '--published 2024-01-10 --as-of 2025-01-01 --retrieved 2025-02-01 '
           '--relation supports --standing current --arxiv 2401.12345v1')
    run(cmd,"absent")
    run(cmd.replace("v1",""),"versioned")
    run(cmd.replace("v1","v3",1),"matching")
    run(cmd.replace("v1","v3"))
    row = cli.load_log(root).audit["literature"]["C1"][0]
    assert research_checks.eligible(row) and "2401.12345v3" in research_checks.describe_work(row)
    assert not research_checks.eligible(dict(row,arxiv=None))
    source.write_text("changed")
    assert "2401.12345v3" in run("audit")


def test_revisions(session,tmp_path):
    root,run,r = strict(session,tmp_path)
    (root/"old.txt").write_text("Baseline 100   ms.")
    (root/"prior.json").write_text('{"overclaim":"resolved","R2.a":"open"}')
    (root/"manifest.json").write_text('{"R1":"other.csv","unused":"unused.csv"}')
    r.update(previous="old.txt", prior_status="prior.json", manifest="manifest.json")
    r["replies"][0].update(status="changed",outcome="partial")
    submit(root,run,r)
    result=cli.load_log(root).audit["dossiers"]["C1"]["comparisons"]
    assert result["replies"]["overclaim"]["regression"]
    assert result["replies"]["overclaim"]["anchor"] == "pre-existing"
    assert result["unmatched_prior"] == ["R2.a"]
    assert result["manifest"] == dict(unlinked=["unused"],unlisted=["R2"],different=["R1"])
    (root/"old.txt").write_text("Different sentence.")
    run("host_plan","changed or missing")
    submit(root,run,r)
    assert cli.load_log(root).audit["dossiers"]["C1"]["comparisons"]["replies"]["overclaim"]["anchor"]=="new"
    r["replies"]=[dict(objection="overclaim",response="soon",status="planned",pending="test",outcome="resolved")]
    submit(root,run,r,"outcome")


@pytest.mark.parametrize("raw", ["time\n","time,time\n1,2","time\nNaN","time\n3,4"])
def test_series_rejects_bad_data(raw):
    with pytest.raises(ValueError):
        reconciliation.mean_check(raw, dict(column="time",unit="ms",plotted="80",tolerance="0"))


def test_series_and_panels(session,tmp_path):
    root,run,r=strict(session,tmp_path)
    r["figures"]=[dict(page=1,label="Fig 1",role=role,panel=p,finding="verified")
                  for p,role in [("A","concept"),("B","plot")]]
    r["artifacts"][0].update(page=1,panel="B",series=dict(column="time",unit="ms",plotted="80",tolerance="0"))
    data=dict(record=r, files={})
    reconciliation.compare(root,data)
    assert data["comparisons"]["series"]["R1"] == dict(mean="100",count=1,matches=False)
    audit=dict(contracts=True,displays={"1":{"Fig 1":{"status":"match"}}},dossiers={"C1":data})
    audit["panel_reads"]={"1":{"Fig 1":{"B":{"run":"R1"}}}}
    assert not list(contracts.coverage(audit,["C1"]))
    r["artifacts"][0]["panel"]="A"
    with pytest.raises(ValueError,match="plot"):
        reconciliation.compare(root,data)
    r["figures"][1]["panel"]="A"
    assert any("Conflicting" in e for e in contracts.coverage(audit,["C1"]))


def test_unlinked_secondary_claim(session,tmp_path):
    root,run=session
    paper=tmp_path/"source.md"
    paper.write_text("We improve accuracy.\nWe reduce latency by 30%.")
    run(f"init {paper} --force --contracts")
    run('add_claim --text "Accuracy improves" --section Abstract --claim_type empirical')
    record=dict(types=["measurement"],contract=dict(sections=["abstract"],clauses=[],runs=[],objections=[]),
                sections=[dict(section="abstract",line=1,quote="improve accuracy",relation="supports")],
                alternatives=[dict(explanation="selection",test="check split")])
    submit(root,run,record)
    assert json.loads(run("screen"))["unanchored_lines"] == [2]


def test_theory_and_cross_references(session,tmp_path):
    root, run=session
    (tmp_path/"source.md").write_text(
        "For every y, f(y) is finite.\nThe graph is connected in Fig. 3.\n"
        "There exists a unique optimum.\nThe arrows in Figure 4 point left.")
    run(f"init {tmp_path}/source.md --contracts --force")
    assert json.loads(run("screen"))["unanchored_lines"] == [1,2,3,4]
