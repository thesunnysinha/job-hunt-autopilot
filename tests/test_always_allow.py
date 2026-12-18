"""Always allow: the user's standing yes for a kind of approval, saved on their own panel. Only kinds that change
nothing outside the user's own job-site profiles can be always allowed; sends, accounts, terms and hard stops can't."""
from pathlib import Path

import jobhunt.gates as g

PLUGIN = Path(__file__).resolve().parents[1] / "plugin"


def safety(**kw):
    return g.safety_gate(g.SafetyInput(**kw))


def test_always_allowed_uploads_cover_a_new_base_resume():
    assert not safety(action="upload_file", file_version="v2", approved_version="v1").allow
    d = safety(action="upload_file", file_version="v2", approved_version="v1", always_allowed=True, base_version="v2",
               file_kind="resume")
    assert d.allow and "always" in d.reasons[0].lower()
    assert not safety(action="upload_file", always_allowed=True).allow   # not known to be the base resume
    assert not safety(action="upload_file", always_allowed=True, file_version="v2").allow   # base version unknown
    # a file made from an older base resume, or any other file, is not the user's current base resume
    assert not safety(action="upload_file", always_allowed=True, file_version="v1", base_version="v2").allow
    assert not safety(action="upload_file", always_allowed=True, file_version="v2", base_version="v2",
                      file_kind="resume", tailor_allowed=False).allow
    # a cover letter is new writing the user has not seen: Always allow for resumes never covers it
    for kind in ("cover_letter", ""):
        assert not safety(action="upload_file", always_allowed=True, file_version="v2", base_version="v2",
                          file_kind=kind).allow


def test_a_panel_approval_never_covers_a_file_from_an_older_base_resume():
    assert not safety(action="upload_file", file_version="v1", approved_version="v1", base_version="v2").allow
    assert safety(action="upload_file", file_version="v2", approved_version="v2", base_version="v2").allow


def test_a_file_the_tailor_gate_refused_is_never_uploaded():
    assert not safety(action="upload_file", user_approved=True, tailor_allowed=False).allow


def test_guard_blocks_claude_writing_always_allow():
    import guardlib
    for payload in ({"path": "profile/main", "data": {"alwaysAllow": {"upload_file": "now"}}},
                    {"docs": [{"path": "profile/main", "data": "{\"alwaysAllow\": {}}"}]}):
        assert guardlib.check_tool("mcp__claude-artifacts__db_write", payload)
    # a write from a local file hides its fields from the guard, so protected collections refuse it
    files = {"slug": "x", "files": [{"op": "merge", "path": "profile/main", "file_path": "/w/p.json"}]}
    assert guardlib.check_tool("mcp__claude-artifacts__db_write_files", files)
    other = {"slug": "x", "files": [{"op": "set", "path": "runs/r1", "file_path": "/w/r.json"}]}
    assert guardlib.check_tool("mcp__claude-artifacts__db_write_files", other) is None


def test_profile_updates_keep_their_own_standing_yes():
    assert not safety(action="edit_platform_profile", field="location", always_allowed=True).allow
    assert safety(action="edit_platform_profile", field="skills", auto_fix_profiles=True).allow
    for f in ("login", "password", "email", "phone", "contact", "resume"):
        assert not safety(action="edit_platform_profile", field=f, auto_fix_profiles=True, always_allowed=True).allow


def test_always_allowed_follows():
    assert not safety(action="follow_company").allow
    assert safety(action="follow_company", always_allowed=True).allow


def test_sends_accounts_terms_and_hard_stops_are_never_always_allowed():
    for action in ("send_message", "send_reply", "create_account", "accept_terms"):
        d = safety(action=action, always_allowed=True)
        assert not d.allow and "each time" in d.reasons[0], action
        assert safety(action=action, user_approved=True).allow, action
    for action in ("type_password", "type_otp", "solve_captcha", "bypass_bot_check", "payment"):
        assert not safety(action=action, always_allowed=True, user_approved=True).allow
    assert not safety(action="complete_human_check", always_allowed=True).allow
    assert not safety(action="submit_application", always_allowed=True).allow


def test_panel_offers_allow_and_always_allow_per_kind():
    html = (PLUGIN / "skills/setup-dashboard/references/dashboard.html").read_text()
    for s in ("function alwaysCard", "alwaysAllow", "Always allow", "Stop always allowing", "ALWAYS_KINDS",
              "upload_file", "autoFixProfiles", "follow_company", "Allow uploads of this resume"):
        assert s in html, s


def test_runs_pass_the_panel_choice_to_the_gate():
    gates = (PLUGIN / "skills/job-gates/SKILL.md").read_text()
    assert "always_allowed" in gates and "alwaysAllow" in gates
    for f in ("skills/apply-job-boards/SKILL.md", "agents/applicator.md", "skills/sync-platforms/SKILL.md"):
        text = (PLUGIN / f).read_text()
        assert "alwaysAllow.upload_file" in text and "base_version" in text and "file_kind" in text, f
    linkedin = (PLUGIN / "skills/apply-linkedin/SKILL.md").read_text()
    assert "alwaysAllow.follow_company" in linkedin and "`follow_company`" in linkedin and "user_approved" in linkedin
    assert "alwaysAllow" in (PLUGIN / "docs/SETTINGS.md").read_text()


def test_stop_always_allowing_clears_the_saved_kind():
    html = (PLUGIN / "skills/setup-dashboard/references/dashboard.html").read_text()
    assert "m[k]=on?new Date().toISOString():null" in html and "delete m[k]" not in html   # the panel's update merges, so a missing key stays
