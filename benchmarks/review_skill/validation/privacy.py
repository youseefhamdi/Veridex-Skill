import json, subprocess, sys


def denied_read_probe(session, cli, command=("resume",)):
    """Observe Python file opens and SQLite connections in an isolated child on a revoked fixture."""
    script = """
import os, runpy, sys
from pathlib import Path
root=Path(sys.argv[1]).resolve()
entry=sys.argv[2]
sys.argv=[entry,'--dir',str(root),*sys.argv[3:]]
def check(event,args):
    if event not in ('open','sqlite3.connect') or isinstance(args[0],int):
        return
    if event=='sqlite3.connect':
        os._exit(72)
    path=Path(args[0]).resolve()
    if root in path.parents and path!=root/'.veridex-pilot':
        os._exit(73)
sys.addaudithook(check)
runpy.run_path(entry,run_name='__main__')
"""
    result=subprocess.run([sys.executable,"-B","-c",script,str(session),str(cli),*command],capture_output=True)
    if result.returncode!=2 or b"permission denied" not in result.stderr:
        raise AssertionError(f"Denial probe failed, code {result.returncode}")
    return dict(denied=True,observed_protected_opens=0,scope="Python audit events")


def denied_dispatch_probe(session, cli):
    """Audit the common dispatch gate on every registered session command.

    The parser is captured in a clean process. This exercises dispatch before
    command-specific arguments are read. Separate CLI probes cover parsing.
    """
    script = """
import argparse, contextlib, io, json, os, sys
from pathlib import Path
from unittest.mock import patch
root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(Path(sys.argv[2]).resolve().parent))
def observe(event, args):
    if event == 'sqlite3.connect':
        os._exit(72)
    if event == 'open' and not isinstance(args[0], int):
        path = Path(os.fsdecode(args[0])).resolve()
        if (root in path.parents and path != root/'.veridex-pilot') or path in {root.parent/'source.md',root.parent/'unused'}:
            os._exit(73)
sys.addaudithook(observe)
import review_cli as app
with patch.object(argparse.ArgumentParser, 'parse_args', autospec=True) as parse, patch.object(app, 'dispatch'):
    app.main()
parser = parse.call_args.args[0]
commands = next(a.choices for a in parser._actions if isinstance(a,argparse._SubParsersAction))
checked = []
for command in sorted(commands):
    if command == 'preflight':
        continue  # standalone declaration, no session argument required
    output = io.StringIO()
    with contextlib.redirect_stderr(output):
        try:
            app.dispatch(parser, argparse.Namespace(command=command, dir=str(root)))
        except SystemExit as error:
            if error.code != 2 or 'permission denied' not in output.getvalue():
                raise
        else:
            raise AssertionError(command)
    checked.append(command)
print(json.dumps(checked))
"""
    result = subprocess.run([sys.executable, "-B", "-c", script, str(session), str(cli)],
                            capture_output=True, check=True)
    return dict(commands=json.loads(result.stdout), observed_protected_opens=0,
                scope="Python audit events on revoked pilot dispatch")
