"""Capture only the public synthetic checks for the website's offline replay."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]


def capture():
    operations = []
    with tempfile.TemporaryDirectory() as directory:
        session = Path(directory) / "session"
        cli = ["veridex/review_cli.py", "--dir", str(session)]
        for key, args in [
            ("init", cli + ["init", "examples/response-study.md", "--contracts"]),
            ("screen", cli + ["screen"]),
            ("reason", cli + ["reason"]),
            ("objection", ["examples/check_criticism.py"]),
            ("audit", cli + ["audit"]),
        ]:
            start = time.perf_counter()
            output = subprocess.check_output([sys.executable, "-B", *args], cwd=ROOT, text=True)
            elapsed = round((time.perf_counter() - start) * 1000)
            operations.append({
                "operation": key,
                "command": "python3 " + " ".join(args).replace(str(session), "session"),
                "elapsed_ms": elapsed,
                "output": output.replace(str(session), "session").strip()
                if key in ("init", "audit") else json.loads(output),
            })
    return operations


if __name__ == "__main__":
    data = json.dumps(capture(), indent=2, ensure_ascii=False)
    (ROOT / "docs/operations.json").write_text(data + "\n", encoding="utf-8")
    # Embed the same data for offline playback when opened with file://.
    page = ROOT / "docs/index.html"
    html = page.read_text(encoding="utf-8")
    marker = '<script type="application/json" id="operations">'
    start = html.index(marker) + len(marker)
    end = html.index("</script>", start)
    compact = json.dumps(json.loads(data)).replace("<", r"\u003c")
    page.write_text(html[:start] + compact + html[end:], encoding="utf-8")
