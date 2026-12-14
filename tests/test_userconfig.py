import json
import subprocess
import sys
from pathlib import Path

ROOT = (Path(__file__).resolve().parents[1] / "plugin")
sys.path.insert(0, str(ROOT / "scripts"))
import jobhunt_userconfig as uc  # noqa: E402

SCRIPT = ROOT / "scripts" / "jobhunt_userconfig.py"


def env(**kw):
    return {f"CLAUDE_PLUGIN_OPTION_{k.upper()}": v for k, v in kw.items()}


def test_manifest_options_match_the_script():
    manifest = json.loads((ROOT / ".claude-plugin/plugin.json").read_text())
    assert set(manifest["userConfig"]) == set(uc.OPTIONS)
    for key, spec in manifest["userConfig"].items():
        assert spec.get("sensitive") is not True, key  # nothing secret goes in the options
        assert spec.get("required") is False, key


def test_read_checks_and_clamps():
    values, bad = uc.read(env(target_roles="  AI Engineer,\n ML Engineer ", total_experience_years="4.5", notice_days="30",
                              quick_apply_only="true", parallel_platforms="9", run_budget_minutes="90", referral_mode="OFF"))
    assert values == {"roles": "AI Engineer, ML Engineer", "totalExp": "4.5", "noticeDays": "30", "quickApplyOnly": True,
                      "runBudgetMinutes": 90, "referralMode": "off"}
    assert bad == ["parallel_platforms: must be between 1 and 6"]
    assert uc.read(env(quick_apply_only="maybe", referral_mode="all"))[1] == [
        "quick_apply_only: not true or false", "referral_mode: must be one of contacts, off"]
    assert uc.read({"CLAUDE_PLUGIN_OPTION_locations": "Pune"})[0] == {"locations": "Pune"}
    assert uc.read(env(target_roles="x" * 301))[0] == {}


def test_seed_never_overwrites_the_panel():
    e = env(target_roles="AI Engineer", notice_days="30", parallel_platforms="2")
    out = uc.seed({"roles": "Data Scientist", "noticeDays": "", "parallelPlatforms": None}, e)
    assert out == {"set": {"noticeDays": "30", "parallelPlatforms": 2}, "kept": ["roles"], "invalid": []}


def test_notice_is_silent_without_options():
    assert uc.notice({}) == ""
    text = uc.notice(env(locations="Bengaluru, Remote", notice_days="abc"))
    assert '"locations": "Bengaluru, Remote"' in text and "notice_days: not a number" in text


def test_cli(tmp_path):
    e = {"PATH": "/usr/bin:/bin", **env(target_roles="AI Engineer")}
    r = subprocess.run([sys.executable, str(SCRIPT), "notice"], capture_output=True, text=True, env=e)
    assert r.returncode == 0 and json.loads(r.stdout)["hookSpecificOutput"]["hookEventName"] == "SessionStart"
    r = subprocess.run([sys.executable, str(SCRIPT), "notice"], capture_output=True, text=True, env={"PATH": "/usr/bin:/bin"})
    assert r.returncode == 0 and r.stdout == ""
    r = subprocess.run([sys.executable, str(SCRIPT), "seed"], input='{"profile": {}}', capture_output=True, text=True, env=e)
    assert json.loads(r.stdout)["set"] == {"roles": "AI Engineer"}
    r = subprocess.run([sys.executable, str(SCRIPT), "seed"], input="nope", capture_output=True, text=True, env=e)
    assert r.returncode == 2
    hooks = json.loads((ROOT / "hooks/hooks.json").read_text())
    cmds = [h["command"] for g in hooks["hooks"]["SessionStart"] for h in g["hooks"]]
    assert any("jobhunt_userconfig.py\" notice" in c for c in cmds)
