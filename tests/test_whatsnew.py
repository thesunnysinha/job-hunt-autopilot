"""What's new after an update: the changelog entries between the version a user last saw and the installed one."""
import json
import subprocess
import sys
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1] / "plugin"
SCRIPT = PLUGIN / "scripts" / "jobhunt_whatsnew.py"
sys.path.insert(0, str(SCRIPT.parent))

import jobhunt_whatsnew as wn  # noqa: E402

LOG = """# Changelog

Intro line.

## [Unreleased]

### Added
- Not released yet. More words.

## [0.3.0] - 2026-12-03

### Added
- Run lock: only one hunt runs at a time. A run creates `lock/run` first.
- The `jobhunt_workflow.py lock` step hands over a stale lock.

### Fixed
- Years answers with units are read as numbers.

## [0.2.0] - 2026-12-02

### Changed
- Panel shows the plugin version
  on two lines. Second sentence here.

## [0.1.0] - 2026-12-01

### Added
- First release.
"""


def texts(out):
    return [(r["version"], [i["text"] for i in r["items"]]) for r in out["releases"]]


def test_between_versions_newest_first_without_unreleased():
    out = wn.whatsnew(LOG, "0.1.0", "0.3.0")
    assert [r["version"] for r in out["releases"]] == ["0.3.0", "0.2.0"]
    assert out["releases"][0]["date"] == "2026-12-03"
    assert texts(out)[0][1] == [
        "Run lock: only one hunt runs at a time.",
        "The `jobhunt_workflow.py lock` step hands over a stale lock.",
        "Years answers with units are read as numbers.",
    ]
    assert out["releases"][0]["items"][2]["kind"] == "Fixed"
    assert texts(out)[1][1] == ["Panel shows the plugin version on two lines."]
    assert out["more"] == 0 and out["from"] == "0.1.0" and out["to"] == "0.3.0"


def test_no_earlier_version_shows_only_the_installed_one():
    for frm in ("none", "", None):
        assert [r["version"] for r in wn.whatsnew(LOG, frm, "0.2.0")["releases"]] == ["0.2.0"]


def test_same_or_newer_seen_version_shows_nothing():
    assert wn.whatsnew(LOG, "0.3.0", "0.3.0")["releases"] == []
    assert wn.whatsnew(LOG, "0.9.0", "0.3.0")["releases"] == []


def test_installed_version_without_a_section_shows_older_ones_and_no_version_shows_nothing():
    assert wn.whatsnew(LOG, "0.1.0", "0.2.5")["releases"] == [{"version": "0.2.0", "date": "2026-12-02", "items": [{"kind": "Changed", "text": "Panel shows the plugin version on two lines."}]}]
    assert wn.whatsnew(LOG, "0.1.0", "")["releases"] == []


def test_limit_counts_what_is_left_out():
    out = wn.whatsnew(LOG, "0.1.0", "0.3.0", limit=2)
    assert sum(len(r["items"]) for r in out["releases"]) == 2 and out["more"] == 2
    assert [r["version"] for r in out["releases"]] == ["0.3.0"]


def test_long_first_sentence_is_cut_at_a_word():
    long = "## [1.0.0] - 2026-12-05\n\n### Added\n- " + "word " * 80 + "end.\n"
    text = wn.whatsnew(long, "0.9.0", "1.0.0")["releases"][0]["items"][0]["text"]
    assert len(text) <= wn.MAX_CHARS and text.endswith("...") and " wor..." not in text


def run(*args):
    r = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def test_cli_reads_the_installed_manifest_and_changelog():
    ver = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text())["version"]
    out = run("--from", "0.0.1", "--limit", "3")
    assert out["to"] == ver and out["releases"][0]["version"] == ver
    assert sum(len(r["items"]) for r in out["releases"]) == 3


def test_cli_falls_back_to_the_codex_manifest(tmp_path):
    (tmp_path / ".codex-plugin").mkdir()
    (tmp_path / ".codex-plugin" / "plugin.json").write_text(json.dumps({"version": "0.3.0"}))
    (tmp_path / "CHANGELOG.md").write_text(LOG)
    assert wn.installed_version(tmp_path) == "0.3.0"
    out = run("--from", "0.2.0", "--root", str(tmp_path))
    assert [r["version"] for r in out["releases"]] == ["0.3.0"]


def test_missing_changelog_is_empty_not_an_error(tmp_path):
    out = run("--from", "0.1.0", "--to", "0.3.0", "--root", str(tmp_path))
    assert out["releases"] == [] and out["more"] == 0


def test_notice_points_to_whats_new(tmp_path):
    import os
    import time
    env = {**os.environ, "JOBHUNT_STATE_DIR": str(tmp_path)}
    (tmp_path / "latest").write_text(f"{time.time()} 0.0.0")
    (tmp_path / "version").write_text("0.1.0")
    out = subprocess.run([sys.executable, str(SCRIPT.with_name("jobhunt_migrate.py")), "notice"], capture_output=True, text=True, env=env).stdout
    assert "upgrade-plugin" in out and "what's new" in out and "--from" not in out


def test_upgrade_skills_show_whats_new_and_save_the_version_last():
    shared = (PLUGIN / "skills" / "upgrade-plugin" / "SKILL.md").read_text()
    assert "scripts/jobhunt_whatsnew.py --from" in shared and "whatsNew" in shared
    assert "only after every step" in shared.lower()
    codex = (PLUGIN / "codex-skills" / "upgrade-plugin" / "SKILL.md").read_text()
    assert "scripts/jobhunt_whatsnew.py" in codex and "whatsNew" in codex


def test_panel_shows_whats_new_for_two_weeks_on_overview():
    html = (PLUGIN / "skills" / "setup-dashboard" / "references" / "dashboard.html").read_text()
    assert "function whatsNew()" in html and 'S.tab==="overview"?whatsNew():null' in html
    assert "w.to!==S.meta.pluginVersion" in html and "14*864e5" in html


def test_versions_with_a_prefix_suffix_or_two_parts_parse():
    assert wn.vt("v0.2.0") == wn.vt("0.2.0") == wn.vt("0.2") == wn.vt("0.2.0-rc1") == (0, 2, 0)
    assert [r["version"] for r in wn.whatsnew(LOG, "v0.1.0", "0.3.0")["releases"]] == ["0.3.0", "0.2.0"]
    assert [r["version"] for r in wn.whatsnew(LOG, "0.2", "0.3.0")["releases"]] == ["0.3.0"]


def test_unreadable_from_is_flagged():
    out = wn.whatsnew(LOG, "latest", "0.3.0")
    assert out["fromUnreadable"] is True and [r["version"] for r in out["releases"]] == ["0.3.0"]
    assert "fromUnreadable" not in wn.whatsnew(LOG, "none", "0.3.0")


def test_upgrade_keeps_saved_whats_new_when_nothing_new_and_never_rolls_back():
    shared = (PLUGIN / "skills" / "upgrade-plugin" / "SKILL.md").read_text()
    assert "leave the saved `whatsNew` as it is" in shared and "write nothing to `meta/main`" in shared and "plain text" in shared
    assert "A step is done when" in shared and "fromUnreadable" in shared
    codex = (PLUGIN / "codex-skills" / "upgrade-plugin" / "SKILL.md").read_text()
    assert "missing or older than the installed plugin" in codex and "Never save a version older" in codex


def test_heading_without_a_date_keeps_its_first_bullet():
    log = "## [1.0.0]\n- Run lock: one at a time. More.\n"
    r = wn.whatsnew(log, "0.9.0", "1.0.0")["releases"][0]
    assert r["date"] == "" and r["items"] == [{"kind": "", "text": "Run lock: one at a time."}]


def test_abbreviations_and_code_spans_do_not_end_a_sentence():
    assert wn.first_sentence("Sites are paced, e.g. LinkedIn waits longer. Next.") == "Sites are paced, e.g. LinkedIn waits longer."
    assert wn.first_sentence("Runs `a. B` first. Then more.") == "Runs `a. B` first."
    cut = wn.first_sentence("word " * 25 + "`jobhunt_answers.py ready --with many options` end.")
    assert cut.endswith("...") and cut.count("`") % 2 == 0


def test_setup_saves_the_version_so_the_first_update_has_a_base():
    assert "`meta/main` `{pluginVersion, upgradedAt}`" in (PLUGIN / "skills" / "setup-dashboard" / "SKILL.md").read_text()
    assert "pluginVersion" in (PLUGIN / "codex-skills" / "job-hunt-setup" / "SKILL.md").read_text()


def test_panel_card_reads_text_items_and_one_v():
    html = (PLUGIN / "skills" / "setup-dashboard" / "references" / "dashboard.html").read_text()
    assert 'typeof x.text==="string"?x.text' in html and 'replace(/^v/,"")' in html
