"""Run both shipped ZIPs through their installed CLI in isolated subprocesses."""
import json
from pathlib import Path
import shlex
import subprocess
import sys
from zipfile import ZipFile

import pymupdf
import pytest

DIST = Path(__file__).resolve().parents[1]


def manuscript(path):
    with pymupdf.open() as pdf:
        page = pdf.new_page(width=400,height=285)
        for i,line in enumerate([
            "Matched latency study",
            "Baseline 100 ms, proposed 80 ms.",
            "The abstract claims a 2x speedup.",
            "Same device, batch and test inputs.",
            "Figure 1. A: stages. B: mean latency (ms)."]):
            page.insert_text((25,30+22*i),line,fontsize=12)
        page.insert_text((25,155),"A    Input -> Model")
        page.insert_text((190,155),"B    Latency (ms)")
        for y,label,width in [(180,"Base",100),(210,"Ours",80)]:
            page.insert_text((190,y),label)
            page.draw_rect((225,y-10,225+width,y),fill=(0.3,0.5,0.7))
            page.insert_text((230+width,y),str(width))
        pdf.save(path)


@pytest.mark.parametrize("compact", [False, True])
@pytest.mark.parametrize("private", [False, True])
@pytest.mark.parametrize("journal", [False, True])
def test_distribution(tmp_path,compact,private,journal,enhanced=False):
    archive = "veridex-compact.zip" if compact else "veridex.zip"
    with ZipFile(DIST/archive) as z:
        assert z.testzip() is None
        z.extractall(tmp_path)
    skill=tmp_path/"veridex"
    assert (skill/"SKILL.md").read_text().splitlines()[1] == "name: veridex"
    assert 'display_name: "Veridex"' in (skill/"agents/openai.yaml").read_text()
    assert (skill/"assets/veridex.svg").is_file()
    assert (skill/"LICENSE").read_bytes() == (DIST/"LICENSE").read_bytes()
    if compact:
        guide = subprocess.check_output([sys.executable, str(skill/"review_cli.py"), "guide", "SKILL", "HOST"],
                                        cwd=tmp_path, text=True)
    else:
        guide = (skill/"SKILL.md").read_text() + (skill/"HOST.md").read_text()
    assert "ready --contracts" in guide
    root=tmp_path/"session"
    def run(cmd,error=None):
        args = shlex.split(cmd)
        protected = private and args[0] in {
            "add_claim", "update_claim", "add_note", "step", "display", "panel_read", "visual", "math", "outline",
            "profile", "adjudicate", "journal_check", "verify", "decision", "dossier", "host_review", "host_plan"}
        command = ["private"] if protected else args
        proc=subprocess.run([sys.executable,str(skill/"review_cli.py"),"--dir",str(root),
                             *command],cwd=tmp_path,text=True,input=json.dumps(args) if protected else None,
                            capture_output=True,timeout=30)
        if protected and not error:
            assert proc.stdout.strip()=="Private write completed", proc.stderr
        if error is not None:
            assert proc.returncode and error in proc.stderr, proc.stderr
        else:
            assert proc.returncode==0, proc.stderr
        return proc.stdout

    manuscript(tmp_path/"paper.pdf")
    intake = next(s for s in guide.splitlines() if s.startswith("init paper.pdf --contracts --")
                  and ("--journal" in s) == journal and ("--confidential" in s) == private)
    run(intake + ("" if private else " --allow-search"))
    mode = "ready --contracts " + ("--confidential" if private else "--public")
    assert mode in guide.splitlines()
    assert json.loads(run(mode, ""))["blockers"] > 0
    run("visual 1")
    run('panel_read 1 "Figure 1" --panel B --axes "increasing right" --legend "Base Ours" '
        '--denominator "test inputs" --unit ms --uncertainty "not depicted" --readout "100 and 80" --run A')
    assert "2x speedup" in run("screen")
    lines=(root/"paper.md").read_text().splitlines()
    number=lambda snippet: next(i for i,s in enumerate(lines,1) if snippet in s)
    timing=number("Baseline 100")
    abstract=number("abstract claims")
    run(f"read 1 {len(lines)}")
    run('add_claim --text "The speedup is 2x" --section Abstract --claim_type empirical')
    run('visual 1 --status issue --finding "Correct bar lengths, overstated speedup in abstract"')
    run('display 1 "Figure 1" --expect-panel B --status match --finding "Panel B shows 100 and 80 ms as in Results"')
    run('math C1 --operation ratio --values 100 80 --finding "Matched latency ratio"')
    run('update_claim --id C1 --status invalid --reason "Baseline divided by proposed gives 1.25x"')
    run('add_note --text "Baseline timing reported" --section Results')
    run('outline --section summary --content "Matched latency study"')
    run('outline --section strengths --content "Baseline timing is reported" --notes N1')
    run('outline --section weaknesses --content "Speedup overstated relative to baseline" --claims C1')
    if not journal:
        run('outline --section overall_score --content 4')
    run('step --target C1 --why Speedup --action Recompute --found Overstatement')
    (root/"prior.txt").write_text("arXiv:2401.12345v2\nMatched latency protocol.")
    if not private:
        run('literature C1 --query protocol --url https://arxiv.org/abs/2401.12345v2 '
            '--passage "Matched latency protocol." --source-file session/prior.txt --comparison context '
            '--published 2024-02-01 --as-of 2025-01-01 --retrieved 2025-02-01 '
            '--relation context --standing unknown --arxiv 2401.12345v2')
    (root/"run.csv").write_text("time\n78\n82\n")
    (root/"config.json").write_text('{"unit":"ms"}')
    (root/"old.txt").write_text("Baseline 100 ms, proposed 80 ms.")
    (root/"runs.json").write_text('{"A":"run.csv"}')
    record=dict(types=["measurement"],contract=dict(sections=["abstract","results"],clauses=[],
                runs=["A"],objections=["R1.a"]),previous="old.txt",manifest="runs.json",
        sections=[dict(section="abstract",line=abstract,quote="2x speedup",relation="supports"),
                  dict(section="results",line=timing,quote="100 ms, proposed 80 ms",relation="contradicts",scope="Identical device, batch and test inputs")],
        alternatives=[dict(explanation="Different batch",test="Check input conditions",
                           outcome="disfavored",evidence="Same device, batch and test inputs.")],
        figures=[dict(page=1,label="Figure 1",role="concept",panel="A",finding="Input to model"),
                 dict(page=1,label="Figure 1",role="plot",panel="B",finding="100 and 80 ms")],
        artifacts=[dict(run="A",file="run.csv",config="config.json",revision="r1",page=1,
                        figure="Figure 1",panel="B",series=dict(column="time",unit="ms",plotted="80",tolerance="0"))],
        replies=[dict(objection="R1.a",response="Specified baseline",status="clarified",outcome="resolved",
                      line=timing,quote="Baseline 100 ms")])
    (root/"map.json").write_text(json.dumps(record))
    run("dossier C1 --record session/map.json")
    for pair in ("S1 N1","W1 C1"):
        visual = '--page 1 --region bars --display-label "Figure 1" --display-panel B' if pair == "W1 C1" else ""
        run(f'verify {pair} {visual} --line {timing} --quote "Baseline 100 ms, proposed 80 ms" '
            '--challenge "Checked throughput versus latency" --rationale "Timing gives 1.25x" --verdict supported')
    if journal:
        for criterion in ("fit", "contribution", "validation"):
            run(f'journal_check {criterion} --points S1 W1 --finding "Timing is measured but scope is limited"')
    if enhanced:
        run("profile --domain ml --adaptive")
        graph = json.loads(run("graph"))
        assert graph["tensions"] == ["C1"]
        if private:
            assert graph == dict(tensions=["C1"], claims=1, edges=2,
                                 visual_evidence=dict(displays=1, links=1))
        else:
            assert graph["visual_evidence"]["links"][0]["run"] == "A"
        ballot=json.loads(run("ballot W1"))
        votes=[dict(item=ballot["item"],reviewer=name,reason="Baseline ratio below two",
                    verdict="sustain",line=timing,quote="Baseline 100 ms") for name in ("fixture A","fixture B")]
        (root/"votes.json").write_text(json.dumps(votes))
        run("adjudicate W1 --record session/votes.json")
    run("export","host_review")
    run(next(s for s in guide.splitlines() if s.startswith("host_plan --budget 12 --output session/")))
    packet=json.loads((root/"plan.json").read_text())
    assert packet["tasks"]["page/1"]["input"]["initial_panel_reads"]["Figure 1"]["B"]["run"]=="A"
    screen=packet["tasks"]["synthesis"]["input"]["screening"]
    assert abstract not in screen["unanchored_lines"]
    assert any(c["line"]==abstract and c["anchored_claims"]==["C1"] for c in screen["candidates"])
    findings={
        "page/1":"Panel A diagrams the input. B shows 100 and 80 ms, inconsistent with the abstract ratio.",
        "S1/N1":"The baseline is explicitly listed as 100 ms.",
        "W1/C1":"100 divided by 80 is 1.25, below the claimed doubling.",
        "challenge/S1/N1":"The baseline is identified both by label and latency.",
        "challenge/W1/C1":"Equal batch sizes rule out a different throughput ratio.",
        "domain/systems/C1":"Both latency readings use the same device and batch size.",
        "map/C1":"The map preserves both the abstract and the contradictory measured timings.",
        "alternative/C1/1":"Batch size is explicitly held constant.",
        "obligation/C1/measurement":"The device and inputs match. The paper provides no uncertainty interval.",
        "artifact/C1/1":"The average of 78 and 82 is 80 ms, matching the proposed bar.",
        "revision/C1/1":"The old draft already lists the baseline. The response is a clarification.",
        "synthesis":"The sole central claim is speedup. The result is smaller than claimed under matched conditions."}
    if enhanced:
        findings["domain/ml/C1"]="Matched device and batch. Scope limited to supplied runs."
    findings["extract/1"]="Abstract speedup conflicts with measured timings."
    answers={k:dict(status="issue" if k=="page/1" else "supported",finding=findings[k]) for k in packet["tasks"]}
    answers["extract/1"]["spans"]=[dict(line=abstract,quote="2x speedup",disposition="claim",claim="C1")]
    (root/"answers.json").write_text(json.dumps(dict(host="synthetic fixture",confidential=private,plan=packet["plan"],
                                                    budget=12,answers=answers)))
    run(next(s for s in guide.splitlines() if s.startswith("host_review --answers session/")))
    run('decision --confidence medium --reason "Overstated speedup"' +
        (' --recommendation major --revision "Correct the comparison" --weakness W1 --effort analysis --acceptance "Report the matched ratio"' if journal else ""))
    from contract_proof import check_timing_report
    check_timing_report(root,run,"session")
    assert json.loads(run(mode))["mode_match"]
    opposite = "ready --contracts " + ("--public" if private else "--confidential")
    assert not json.loads(run(opposite, ""))["mode_match"]
    assert json.loads(run("receipt"))["blockers"]==0
    run("finalize")
    report=(root/"review.md").read_text()
    assert report.startswith("# Veridex · Scientific peer review")
    for term in ("1.25","mean 80 ms","anchor pre-existing","Figure 1 (B)","2401.12345v2"):
        if private:
            assert term not in report and "Confidential review" in report
        else:
            assert term in report
    (root/"run.csv").write_text("time\n100\n")
    run("export","changed or missing")
    run("finalize","changed or missing")


@pytest.mark.parametrize("compact,private",[(False,False),(True,True)])
def test_enhanced_distribution(tmp_path,compact,private):
    test_distribution(tmp_path,compact,private,True,enhanced=True)
