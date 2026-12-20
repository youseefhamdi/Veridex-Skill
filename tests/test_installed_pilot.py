import json
from pathlib import Path
import shlex
import subprocess
import sys
from zipfile import ZipFile
import pytest

DIST = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("compact",[True,False])
def test_pilot_installed(tmp_path,compact):
    from test_session_store import permit
    with ZipFile(DIST/("veridex-compact.zip" if compact else "veridex.zip")) as z:
        z.extractall(tmp_path)
    skill=tmp_path/"veridex"
    if compact:
        with ZipFile(skill/"review.zip") as z:
            assert json.loads(z.read("session_schema.json"))["$defs"]["permit"]
        assert b"SQLite" in subprocess.check_output([sys.executable,str(skill/"review_cli.py"),"guide","PILOT"])
    permit_path=permit(tmp_path)
    paper=tmp_path/"paper.md"
    from test_review_skill import PAPER
    from test_review_queue import test_batches_and_export as exercise_session
    paper.write_text(PAPER)
    root=tmp_path/"local"
    def invoke(*args):
        return subprocess.run([sys.executable,str(skill/"review_cli.py"),"--dir",str(root),*args],
                              cwd=tmp_path,text=True,capture_output=True)
    result=invoke("init",str(paper),"--pilot","--contracts","--permit",str(permit_path),"--conference","icml")
    assert result.returncode==0,result.stderr
    assert not json.loads(invoke("resume").stdout)["complete"]
    def run(command,error=None):
        result=invoke(*shlex.split(command))
        output=result.stdout+result.stderr
        if error:
            assert result.returncode and error in output,output
        else:
            assert result.returncode==0,output
        return output
    exercise_session((root,run))
    permit(tmp_path,host_authorized=False)
    assert invoke("show").returncode!=0
