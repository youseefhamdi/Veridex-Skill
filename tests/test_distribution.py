"""Catch drift between the marketplace clients and the editable ZIP."""
import json
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins/veridex"


def test_marketplace_targets():
    codex = json.loads((ROOT / ".agents/plugins/marketplace.json").read_text())
    claude = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text())
    assert codex["name"] == claude["name"] == "veridex-community"
    assert ROOT / codex["plugins"][0]["source"]["path"] == PLUGIN
    assert ROOT / claude["plugins"][0]["source"] == PLUGIN
    portable = json.loads((PLUGIN / "plugin.json").read_text())
    compat = json.loads((PLUGIN / ".claude-plugin/plugin.json").read_text())
    assert portable["name"] == compat["name"] == "veridex"
    assert portable["version"] == compat["version"]
    assert (PLUGIN / compat["icon"]).is_file()


def test_marketplace_matches_source_and_archive():
    skills = PLUGIN / "skills"
    with ZipFile(ROOT / "veridex.zip") as archive:
        expected = set(archive.namelist())
        for base in (ROOT, skills):
            files = {p.relative_to(base).as_posix() for p in (base / "veridex").rglob("*")
                     if p.is_file() and "__pycache__" not in p.parts}
            assert files == expected
            for name in files:
                assert (base / name).read_bytes() == archive.read(name), name
