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


def test_plugin_pack_and_installed_versions(tmp_path):
    import subprocess
    import sys

    version = json.loads((PLUGIN / "plugin.json").read_text())["version"]
    with ZipFile(ROOT / "veridex-plugins.zip") as pack:
        pack.extractall(tmp_path)
        root = tmp_path / "veridex-plugins"
        for name in [".agents/plugins/marketplace.json", ".claude-plugin/marketplace.json",
                     "plugins/veridex/plugin.json", "plugins/veridex/.claude-plugin/plugin.json",
                     "plugins/veridex/assets/icon.png", "plugins/veridex/README.md", "requirements.txt", "LICENSE", "INSTALL.md"]:
            assert (root / name).read_bytes() == (ROOT / name).read_bytes()
        with ZipFile(ROOT / "veridex.zip") as editable:
            for name in editable.namelist():
                assert (root / "plugins/veridex/skills" / name).read_bytes() == editable.read(name)
    paths = [root / "plugins/veridex/skills/veridex"]
    for name in ["veridex", "veridex-compact"]:
        with ZipFile(ROOT / f"{name}.zip") as bundle:
            bundle.extractall(tmp_path / name)
        paths.append(tmp_path / name / "veridex")
    for path in paths:
        assert f'version: "{version}"' in (path / "SKILL.md").read_text()
        result = subprocess.check_output([sys.executable, str(path / "review_cli.py"), "--version"],
                                         cwd=tmp_path, text=True)
        assert result.strip() == f"Veridex {version}"


def test_all_archive_checksums():
    from hashlib import sha256
    archives = ("veridex-compact.zip", "veridex-plugins.zip", "veridex.zip")
    expected = [f"{sha256((ROOT / name).read_bytes()).hexdigest()}  {name}" for name in archives]
    assert (ROOT / "SHA256SUMS").read_text().splitlines() == expected
