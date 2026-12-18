import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = (Path(__file__).resolve().parents[1] / "plugin")


def tup(v):
    return tuple(int(x) for x in v.split("."))


def test_manifest_version_matches_changelog():
    ver = json.loads((ROOT / ".claude-plugin/plugin.json").read_text())["version"]
    assert json.loads((ROOT / ".codex-plugin/plugin.json").read_text())["version"] == ver
    heads = re.findall(r"^## \[([^\]]+)\]", (ROOT / "CHANGELOG.md").read_text(), re.M)
    assert heads[0] == "Unreleased"
    releases = [h for h in heads if h != "Unreleased"]
    assert tup(releases[0]) == tup(ver)
    assert all(tup(a) > tup(b) for a, b in zip(releases, releases[1:], strict=False))


@pytest.fixture
def sandbox(tmp_path):
    # Same layout as the repo: the release script at scripts/, the plugin it releases at plugin/.
    plugin = tmp_path / "plugin"
    (plugin / ".claude-plugin").mkdir(parents=True)
    (tmp_path / "scripts").mkdir()
    shutil.copy(ROOT.parent / "scripts/release.py", tmp_path / "scripts/release.py")
    (plugin / ".claude-plugin/plugin.json").write_text('{\n  "name": "x",\n  "version": "1.2.3"\n}\n')
    (tmp_path / ".claude-plugin").mkdir()
    (tmp_path / ".claude-plugin/plugin.json").write_text('{\n  "name": "x",\n  "version": "1.2.3"\n}\n')
    (plugin / "docs").mkdir()
    (plugin / "docs/CODEX.md").write_text("git clone --depth 1 --branch v1.2.3 https://example.invalid/x.git\n")
    (plugin / "scripts").mkdir()
    (plugin / "scripts/jobhunt_migrate.py").write_text('MIGRATIONS = [\n    ("1.2.0", "old", "x"),\n    ("unreleased", "new", "y"),\n]\n')
    (tmp_path / "README.md").write_text('These examples use `v1.2.3`.\nadd "https://example.invalid/x.git#v1.2.3"\nadd x --ref v1.2.3\n')
    return plugin


def run(sb, *args):
    return subprocess.run([sys.executable, str(sb.parent / "scripts/release.py"), *args], capture_output=True, text=True)


def test_release_bumps_and_dates(sandbox):
    (sandbox / "CHANGELOG.md").write_text("# Changelog\n\n## [Unreleased]\n\n### Added\n- New thing.\n\n## [1.2.3]\n\n### Added\n- Old.\n")
    (sandbox / ".codex-plugin").mkdir()
    codex = sandbox / ".codex-plugin/plugin.json"
    codex.write_text('{"name": "x", "version": "1.2.3"}')
    r = run(sandbox, "minor", "--date", "2026-12-09")
    assert json.loads(codex.read_text())["version"] == "1.3.0"
    assert r.returncode == 0, r.stderr
    assert json.loads((sandbox / ".claude-plugin/plugin.json").read_text())["version"] == "1.3.0"
    assert json.loads((sandbox.parent / ".claude-plugin/plugin.json").read_text())["version"] == "1.3.0"
    assert "--branch v1.3.0 " in (sandbox / "docs/CODEX.md").read_text()
    readme = (sandbox.parent / "README.md").read_text()
    assert "#v1.3.0" in readme and "--ref v1.3.0" in readme and "v1.2.3" not in readme
    mig = (sandbox / "scripts/jobhunt_migrate.py").read_text()
    assert '("1.3.0", "new"' in mig and '("1.2.0", "old"' in mig and "unreleased" not in mig
    log = (sandbox / "CHANGELOG.md").read_text()
    assert "## [Unreleased]\n\n## [1.3.0] - 2026-12-09\n\n### Added\n- New thing." in log
    assert log.index("[1.3.0]") < log.index("[1.2.3]")


def test_release_refuses_empty_unreleased(sandbox):
    (sandbox / "CHANGELOG.md").write_text("# Changelog\n\n## [Unreleased]\n\n## [1.2.3]\n\n- Old.\n")
    r = run(sandbox, "patch")
    assert r.returncode != 0 and "Nothing under" in r.stderr
    assert json.loads((sandbox / ".claude-plugin/plugin.json").read_text())["version"] == "1.2.3"


def test_release_dry_run_changes_nothing(sandbox):
    (sandbox / "CHANGELOG.md").write_text("# Changelog\n\n## [Unreleased]\n\n- x\n\n## [1.2.3]\n\n- Old.\n")
    before = (sandbox / "CHANGELOG.md").read_text()
    assert run(sandbox, "major", "--dry-run").returncode == 0
    assert (sandbox / "CHANGELOG.md").read_text() == before
