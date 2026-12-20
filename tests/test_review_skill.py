"""Offline CLI regression and synthetic scientific challenge cases."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import json
from pathlib import Path
import shlex
import sys
from unittest.mock import patch

import pymupdf
import pytest

SKILL = Path(__file__).resolve().parents[1] / "veridex"
sys.path.insert(0, str(SKILL))
import review_cli as cli

PAPER = """Two samples were tested.
Baseline 100 ms, proposed 80 ms.
The abstract claims a 2x speedup.
The font is serif.
Accuracy fell from 92 to 89.
"""


@pytest.fixture
def session(tmp_path):
    paper = tmp_path / "source.md"
    paper.write_text(PAPER)
    root = tmp_path / "review"

    def command(command, error=None):
        out = StringIO()
        with patch.object(sys, "argv", ["review_cli.py", "--dir", str(root), *shlex.split(command)]), \
                redirect_stdout(out), redirect_stderr(out):
            if error:
                with pytest.raises(SystemExit) as exc:
                    cli.main()
                assert exc.value.code != 0 and error in out.getvalue(), out.getvalue()
            else:
                cli.main()
        return out.getvalue()

    command(f"init {paper}")
    return root, command


def outline(run):
    run('read 1 5')
    run('add_claim --text "The speedup is 2x" --section Abstract --claim_type empirical')
    run('update_claim --id C1 --status invalid --reason "Baseline 100 ms, proposed 80 ms"')
    run('add_note --text "Baseline timing reported" --section Results')
    run('outline --section summary --content "Timing study"')
    run('outline --section strengths --content "Baseline timing is reported" --notes N1')
    run('outline --section weaknesses --content "Speedup overstated relative to baseline" --claims C1')
    run('outline --section overall_score --content 4')
    run('step --target C1 --why Speedup --action Recompute --found Overstatement')
    assert "1.25" in run('math C1 --operation ratio --values 100 80 --finding "Same units"')


def verify(run):
    for pair in ['S1 N1', 'W1 C1']:
        run(f'verify {pair} --line 2 --quote "Baseline 100 ms, proposed 80 ms" '
            '--challenge "Checked throughput versus latency" --rationale "Timing gives 1.25x" --verdict supported')
    run('decision --confidence medium --reason "Primary speedup overstated"')



def submit(root,run,data,error=None):
    (root/"record.json").write_text(json.dumps(data))
    return run(f"dossier C1 --record {root}/record.json",error)
