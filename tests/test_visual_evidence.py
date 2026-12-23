"""Exercise visual evidence gates against real rendered page pixels."""
import json

import pymupdf

from test_review_skill import cli, outline, session
import audit
import research_checks


def start(session, tmp_path):
    root, run = session
    pdf = tmp_path / "figures.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((30, 60), "Figure 1. Timing")
        page.insert_text((30, 100), "Figure 1. More timing")
        doc.save(pdf)
    run(f'init {tmp_path}/source.md --pdf {pdf} --force')
    outline(run)
    run('visual 1 --status clear --finding "Baseline 100 ms, proposed 80 ms"')
    return root, run


READ = ('panel_read 1 "Figure 1" --axes right --legend baseline --denominator samples '
        '--unit ms --uncertainty none --readout 100 --run R1 --panel ')
DISPLAY = 'display 1 "Figure 1" --status match --finding "Baseline timing"'
BOX = ' --claim-line 3 --claim-quote "The abstract claims a 2x speedup." --box '
VERIFY = (' --page 1 --region bars --line 2 --quote "Baseline 100 ms, proposed 80 ms" '
          '--challenge "Checked throughput versus latency" --rationale "Timing gives 1.25x" --verdict supported')


def test_crop_and_coverage(session, tmp_path):
    root, run = start(session, tmp_path)
    run(READ + "A")
    run(READ + "ａ", "already recorded")
    assert "touches_edge" in run(DISPLAY + " --expect-panel A --expect-panel B" + BOX + "0 1 400 200")
    assert "Missing panels B" in run("visual 1")
    run(DISPLAY + " --expect-panel A", "Retain")
    run('verify W1 C1' + VERIFY + ' --display-label "Figure 1"', "missing panels")
    run(READ + 'B --recheck "Saw the caption earlier"')
    run(DISPLAY + ' --crop-review "Left page margin blank and axes intact"')
    state = cli.load_log(root).audit
    row = state["displays"]["1"]["Figure 1"]
    assert audit.digest((root / "pages" / f"panel-{row['crop_sha256']}.png").read_bytes()) == row["crop_sha256"]
    assert list(research_checks.display_issues(state, "1")) == ["Check Figure 1 [2] on page 1"]
    run(DISPLAY + BOX + "0 1 410 200")
    assert any("--crop-review" in msg for msg in audit.issues(cli.load_log(root), root))


def test_versioned_links(session, tmp_path):
    root, run = start(session, tmp_path)
    run(READ + "A")
    run(DISPLAY + " --expect-panel A")
    other = 'display 1 "Figure 1 [2]" --status match --finding "Same baseline"'
    run(other)
    verify = 'verify W1 C1' + VERIFY + ' --display-label "Figure 1" --display-panel '
    run(verify + 'B', "exact recorded panel")
    run(verify + 'A')
    run('verify S1 N1' + VERIFY + ' --display-label "Figure 1 [2]"')
    run(DISPLAY)
    graph = json.loads(run("graph"))["visual_evidence"]
    edge = next(edge for edge in graph["links"] if edge["ref"] == "C1")
    assert edge["current"] and edge["issue"] and edge["run"] == "R1"
    assert edge["version"] == next(d["version"] for d in graph["displays"] if d["label"] == "Figure 1")
    log = cli.load_log(root)
    log.audit["panel_reads"]["1"]["Figure 1"]["A"]["run"] = "revised"
    assert "Verify W1/C1" in audit.issues(log, root)
    run(other.replace("Same", "Revised"))
    assert set(cli.load_log(root).audit["checks"]) == {"W1/C1"}
    run('verify S1 N1' + VERIFY)
    run(READ + 'B --recheck "Caption previously inspected"')
    assert not cli.load_log(root).audit["checks"]


def test_private_inventory(session, tmp_path):
    root, run = session
    run(f'init {tmp_path}/source.md --confidential --force')
    assert json.loads(run("graph")) == dict(tensions=[], claims=0, edges=0,
                                            visual_evidence=dict(displays=0, links=0))
