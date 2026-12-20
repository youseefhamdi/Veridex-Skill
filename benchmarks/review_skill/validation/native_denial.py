"""Linux-only local checks on synthetic fixtures. No service or model access."""

import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from test_session_store import permit, pilot
from test_review_skill import cli
from benchmarks.review_skill.validation.privacy import denied_dispatch_probe


def main():
    os.umask(0o077)
    with TemporaryDirectory() as d:
        work = Path(d)
        root, run = pilot.__wrapped__(work)
        trace = work / "trace"

        def inspect(command):
            result = subprocess.run(
                [
                    "strace",
                    "-qq",
                    "-f",
                    "-yy",
                    "-s",
                    "1024",
                    "-e",
                    "trace=open,openat,openat2,connect",
                    "-o",
                    str(trace),
                    sys.executable,
                    "-B",
                    cli.__file__,
                    "--dir",
                    str(root),
                    *shlex.split(command),
                ],
                cwd=work,
                capture_output=True,
                timeout=30,
            )
            return result, trace.read_text().splitlines()

        result, reads = inspect("resume")
        if result.returncode or not any(
            str(root / "review.sqlite3") in row for row in reads
        ):
            raise RuntimeError("Native monitor positive control failed")
        # Positive control for paths outside the database directory.
        original = work / "source.md"
        destination = work / "unused"
        supplement = root / "external-control.md"
        supplement.write_text("synthetic")
        subprocess.run(["strace","-qq","-f","-yy","-e","trace=open,openat,openat2",
                        "-o",str(trace),sys.executable,"-c",
                        "import sys; open(sys.argv[1]).read(); open(sys.argv[2]).read(); open(sys.argv[3], 'x').close()",
                        str(original), str(supplement), str(destination)], check=True)
        control = trace.read_text()
        if any(str(path) not in control for path in (original,supplement,destination)):
            raise RuntimeError("External positive control failed")
        destination.unlink()
        permit(work, host_authorized=False)
        stats = denied_dispatch_probe(root, cli.__file__)
        verified = []
        for command in (
            "resume",
            "show",
            "audit",
            "retention",
            "read 1 5",
            "ready --public",
            "proofread --output unused",
            "reserve --output unused",
            "snapshot --destination unused",
            "restore --destination unused",
            "upgrade --destination unused",
            "migrate --destination unused --permit unused",
            "export",
            "finalize",
            "private",
            "inventory --record unused",
            "reopen",
            "receipt",
            "suspend",
        ):
            result, reads = inspect(command)
            if result.returncode != 2 or b"permission denied" not in result.stderr:
                raise RuntimeError("Expected a policy denial on " + command)
            if not any(str(root / ".veridex-pilot") in row for row in reads):
                raise RuntimeError("Missing authorization event")
            if any(
                (str(root) + "/" in row and str(root / ".veridex-pilot") not in row)
                or str(original) in row or str(destination) in row or '"unused"' in row
                or "connect(" in row
                for row in reads
            ):
                raise RuntimeError(
                    "Unexpected protected open or connection on " + command
                )
            verified.append(command.split()[0])
        return dict(
            dispatch_count=len(stats["commands"]),
            native_denials=verified,
            protected_opens=0,
            connections=0,
            positive_control=True, external_control=True,
            scope="Linux child process open/openat/openat2/connect on revoked synthetic pilot",
        )


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
