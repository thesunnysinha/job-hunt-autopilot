"""The plugin lives in plugin/; the repo root holds only what manages the project."""
import json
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
    assert not (REPO / ".claude-plugin/plugin.json").exists()
    assert not (REPO / ".codex-plugin").exists()


def test_repo_scripts_are_only_the_maintainer_tools():
    assert {p.name for p in (REPO / "scripts").iterdir()} == {"check.sh", "validate.py", "release.py", "package_plugins.py"}
