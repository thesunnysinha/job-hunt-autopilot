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


ROOT_ONLY = {"scripts/check.sh", "scripts/release.py", "scripts/validate.py", "scripts/package_plugins.py"}
# Shared skills name these behind Claude-only session notes or steps; Codex has its own upgrade and setup skills
# and no Telegram mode yet.
CLAUDE_ONLY = {"scripts/jobhunt_migrate.py", "scripts/jobhunt_userconfig.py", "scripts/jobhunt_telegram.py"}
NAMING = {"claude": ("skills", "agents", "workflows", "hooks"),
          "codex": ("skills", "agents", "codex-skills", ".codex", "codex-hooks")}


def test_packages_carry_every_script_their_skills_and_agents_run(tmp_path):
    import re
    assert build(tmp_path).returncode == 0
    plugin = REPO / "plugin"
    for host, folders in NAMING.items():
        named = set()
        for folder in folders:
            for f in (plugin / folder).rglob("*"):
                if f.is_file():
                    named |= set(re.findall(r"scripts/[a-z_]+\.(?:py|sh)", f.read_text(errors="ignore")))
        root = f"job-hunt-autopilot-{host}"
        with ZipFile(tmp_path / f"{root}.zip") as archive:
            names = {n.removeprefix(root + "/") for n in archive.namelist()}
        skip = ROOT_ONLY | (CLAUDE_ONLY if host == "codex" else set())
        assert named - skip <= names, (host, sorted(named - skip - names))


def test_package_entries_extract_readable(tmp_path):
    assert build(tmp_path).returncode == 0
    for zipname in ("job-hunt-autopilot-claude.zip", "job-hunt-autopilot-codex.zip"):
        with ZipFile(tmp_path / zipname) as archive:
            for info in archive.infolist():
                mode = info.external_attr >> 16
                assert info.create_system == 3, info.filename
                if info.filename.endswith("/"):
                    assert stat.S_ISDIR(mode) and mode & 0o755 == 0o755, info.filename
                else:
                    assert stat.S_ISREG(mode) and mode & 0o644 == 0o644, info.filename


def test_every_packaged_script_has_the_scripts_it_imports():
    import ast
    import importlib.util
    spec = importlib.util.spec_from_file_location("package_plugins", REPO / "scripts/package_plugins.py")
    pp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pp)
    for host, extra in pp.HOSTS.items():
        shipped = set(pp.COMMON) | set(extra)
        for rel in sorted(x for x in shipped if x.startswith("scripts/") and x.endswith(".py")):
            tree = ast.parse((ROOT / rel).read_text())
            names = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
            names |= {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module and not n.level}
            for mod in names:
                if (ROOT / "scripts" / f"{mod}.py").exists():
                    assert f"scripts/{mod}.py" in shipped, f"{host}: {rel} imports {mod}, which the package leaves out"
                elif (ROOT / "scripts" / mod).is_dir():
                    assert f"scripts/{mod}" in shipped, f"{host}: {rel} imports {mod}, which the package leaves out"
