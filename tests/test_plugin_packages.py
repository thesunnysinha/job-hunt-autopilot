import json
import stat
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile


REPO = Path(__file__).resolve().parents[1]
ROOT = REPO / "plugin"


def build(output, *args):
    return subprocess.run(
        [sys.executable, str(REPO / "scripts/package_plugins.py"), str(output), *args],
        cwd=REPO, capture_output=True, text=True,
    )


def test_packages_include_their_install_and_runtime_files(tmp_path):
    result = build(tmp_path)
    assert result.returncode == 0, result.stderr
    expected = {
        "claude": {
            ".claude-plugin/plugin.json", ".claude-plugin/marketplace.json", ".mcp.json",
            "scripts/guard.py", "hooks/hooks.json", "agents/gmail-handler.md",
            "workflows/hunt.js", "scripts/jobhunt_answers.py", "THIRD_PARTY_NOTICES.md", "scripts/jobhunt_userconfig.py",
        },
        "codex": {
            ".codex-plugin/plugin.json", ".agents/plugins/marketplace.json",
            ".codex/agents/fit-triager.toml", ".codex/agents/answer-preparer.toml",
            ".codex/agents/link-validator.toml", ".codex/agents/resume-tailor.toml",
            "codex-hooks/hooks.json", "codex-skills/job-hunt-pilot/SKILL.md",
            "codex-skills/job-gates/SKILL.md", "codex-skills/humanize-text/SKILL.md",
            "codex-skills/validate-link/SKILL.md", "codex-skills/tailor-resume/SKILL.md",
            "codex-skills/report-blocker/SKILL.md",
            "scripts/codex_guard.py", "scripts/jobhunt_site.py", "codex-site/build.mjs",
        },
    }
    for host, required in expected.items():
        root = f"job-hunt-autopilot-{host}"
        with ZipFile(tmp_path / f"{root}.zip") as archive:
            names = {name.removeprefix(root + "/") for name in archive.namelist()}
            assert required <= names
            assert {"scripts/jobhunt/gates/fit.py", "skills/setup-dashboard/references/dashboard.html"} <= names
            other = "codex" if host == "claude" else "claude"
            assert f".{other}-plugin/plugin.json" not in names
            assert ".github/workflows/validate.yml" not in names
            assert {"LICENSE", "README.md", "CHANGELOG.md"} <= names
            for doc in ("README.md", "THIRD_PARTY_NOTICES.md"):
                text = archive.read(f"{root}/{doc}").decode()
                assert "](plugin/" not in text and "`plugin/" not in text and '"plugin/' not in text
            assert not any(n.startswith(("plugin/", "tests/")) for n in names)
            market = ".claude-plugin/marketplace.json" if host == "claude" else ".agents/plugins/marketplace.json"
            entry = json.loads(archive.read(f"{root}/{market}"))["plugins"][0]["source"]
            assert entry in ("./", {"source": "local", "path": "./"})
            if host == "claude":
                mode = archive.getinfo(f"{root}/scripts/ensure-deps.sh").external_attr >> 16
                assert mode & stat.S_IXUSR
            assert archive.testzip() is None


def test_package_builder_rejects_a_mismatched_release_tag(tmp_path):
    result = build(tmp_path, "--tag", "v0.0.0")
    assert result.returncode != 0
    assert "does not match plugin version" in result.stderr
    assert not list(tmp_path.iterdir())


def test_codex_package_has_every_shared_skill_and_agent(tmp_path):
    result = build(tmp_path)
    assert result.returncode == 0, result.stderr
    skill_names = {path.parent.name for path in (ROOT / "skills").glob("*/SKILL.md")}
    source_agents = {path.stem for path in (ROOT / "agents").glob("*.md")}
    prefix = "job-hunt-autopilot-codex/"
    with ZipFile(tmp_path / "job-hunt-autopilot-codex.zip") as archive:
        names = set(archive.namelist())
        for skill in skill_names:
            assert prefix + f"codex-skills/{skill}/SKILL.md" in names
        for agent in source_agents:
            assert prefix + f".codex/agents/{agent}.toml" in names
            assert prefix + f"agents/{agent}.md" in names


def test_package_bytes_depend_only_on_the_commit(tmp_path, monkeypatch):
    import time
    first, second = tmp_path / "a", tmp_path / "b"
    monkeypatch.setenv("TZ", "UTC")
    assert build(first).returncode == 0
    time.sleep(2.1)
    monkeypatch.setenv("TZ", "Asia/Kolkata")
    assert build(second).returncode == 0
    for zipname in ("job-hunt-autopilot-claude.zip", "job-hunt-autopilot-codex.zip"):
        assert (first / zipname).read_bytes() == (second / zipname).read_bytes(), zipname
