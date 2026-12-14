"""The plugin lives in plugin/; the repo root holds only what manages the project."""
import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PLUGIN = REPO / "plugin"


def test_marketplaces_point_at_the_plugin_folder():
    claude = json.loads((REPO / ".claude-plugin/marketplace.json").read_text())
    assert [p["source"] for p in claude["plugins"]] == ["./plugin"]
    codex = json.loads((REPO / ".agents/plugins/marketplace.json").read_text())
    assert [p["source"] for p in codex["plugins"]] == [{"source": "local", "path": "./plugin"}]


def test_plugin_manifests_and_parts_are_inside_the_plugin_folder():
    for path in (".claude-plugin/plugin.json", ".codex-plugin/plugin.json", ".mcp.json", "CHANGELOG.md",
                 "requirements-runtime.txt", "hooks/hooks.json", "codex-hooks/hooks.json", "workflows/hunt.js",
                 "skills/run-pipeline/SKILL.md", "agents/applicator.md", "scripts/guard.py", "codex-site/build.mjs"):
        assert (PLUGIN / path).is_file(), path
    for name in ("skills", "agents", "hooks", "workflows", "codex-skills", "codex-hooks", "codex-site", "docs", "assets"):
        assert not (REPO / name).exists(), f"{name} should be under plugin/"
    assert not (REPO / ".codex-plugin").exists()


def test_repo_scripts_are_only_the_maintainer_tools():
    assert {p.name for p in (REPO / "scripts").iterdir() if p.name != "__pycache__"} == {"check.sh", "validate.py", "release.py", "package_plugins.py"}


def test_root_manifest_is_only_a_version_pointer_for_older_installs():
    # Installs before the move check main/.claude-plugin/plugin.json for updates; keep that file answering.
    pointer = json.loads((REPO / ".claude-plugin/plugin.json").read_text())
    real = json.loads((PLUGIN / ".claude-plugin/plugin.json").read_text())
    assert set(pointer) <= {"name", "version", "description", "author"}
    assert (pointer["name"], pointer["version"]) == (real["name"], real["version"])


def test_update_checks_read_the_moved_manifest():
    url = "https://raw.githubusercontent.com/thesunnysinha/job-hunt-autopilot/main/plugin/.claude-plugin/plugin.json"
    assert f'LATEST_URL = "{url}"' in (PLUGIN / "scripts/jobhunt_migrate.py").read_text()
    assert url in (PLUGIN / "skills/update-plugin/SKILL.md").read_text()


def test_installs_carry_the_license_and_notices():
    assert (PLUGIN / "LICENSE").read_bytes() == (REPO / "LICENSE").read_bytes()
    notices = (PLUGIN / "THIRD_PARTY_NOTICES.md").read_text()
    for path in re.findall(r"`([\w./*-]+\.(?:py|js|md))`", notices):
        assert list(PLUGIN.glob(path)), path
    assert not (REPO / "THIRD_PARTY_NOTICES.md").exists()


def test_checks_validate_the_plugin_manifest_not_only_the_marketplace():
    for f in ("scripts/check.sh", ".github/workflows/validate.yml"):
        assert "plugin validate --strict plugin" in (REPO / f).read_text(), f


def test_root_docs_point_into_the_plugin_folder():
    readme = (REPO / "README.md").read_text()
    for target in re.findall(r'(?:src|href)="([^":#]+)"|\]\(([^):#]+)[)#]', readme):
        path = next(t for t in target if t)
        assert (REPO / path).exists(), path


def test_gate_install_hint_names_a_file_that_ships():
    cli = (PLUGIN / "scripts/jobhunt/cli.py").read_text()
    assert "requirements-runtime.txt" in cli and "-r requirements.txt" not in cli


def test_plugin_skills_name_repo_checks_from_the_repo_root():
    for skill in PLUGIN.glob("**/SKILL.md"):
        text = skill.read_text()
        for cmd in ("python3 scripts/validate.py", "python3 -m pytest -q tests"):
            assert cmd not in text, f"{skill}: {cmd} only exists at the repo root"
