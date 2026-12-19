"""The guard's mail and panel rules apply only in job hunt sessions and to the user's panel. Typing rules apply in
every session. Whenever the guard cannot tell, every rule applies."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "plugin"
sys.path.insert(0, str(ROOT / "scripts"))
import guardscope  # noqa: E402

MAIL = "mcp__Gmail__send_message"
DBW = "mcp__claude-artifacts__db_write"
TYPE = "mcp__claude-in-chrome__form_input"


@pytest.fixture(autouse=True)
def dirs(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBHUNT_LEDGER_DIR", str(tmp_path / "ledger"))
    monkeypatch.setenv("JOBHUNT_GUARD_DIR", str(tmp_path / "guard"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    return tmp_path


@pytest.fixture
def cfg(dirs):
    """A user whose panel is known, so sessions without hunt work get no mail rules."""
    return panel_slug(dirs)


def run(name, tool_input, sid="s1", cwd=None, **extra):
    event = {"tool_name": name, "tool_input": tool_input, "hook_event_name": "PreToolUse", **extra}
    if sid is not None:
        event["session_id"] = sid
    if cwd:
        event["cwd"] = str(cwd)
    return guardscope.decide(event)


def personal_mail():
    return {"to": "friend@example.com", "body": "See you at 7"}


def test_personal_mail_in_a_session_without_hunt_work_is_left_alone(cfg):
    assert run(MAIL, personal_mail(), cwd=cfg) is None


def test_mail_rules_follow_hunt_work_even_while_no_panel_is_known():
    assert run(MAIL, personal_mail()) is None       # a session doing other work sends mail the user approved there
    run("Skill", {"skill": "job-hunt-autopilot:check-inbox"})
    assert run(MAIL, personal_mail())               # hunt work: every send needs its gate


def test_mail_rules_apply_once_the_session_does_hunt_work(cfg):
    for name, tool_input in (
        ("Skill", {"skill": "job-hunt-autopilot:check-inbox"}),
        ("Skill", {"skill": "check-inbox"}),
        ("Agent", {"subagent_type": "job-hunt-autopilot:gmail-handler", "prompt": "x"}),
        ("Task", {"subagent_type": "gmail-handler", "prompt": "x"}),
        ("Bash", {"command": f"python3 {ROOT}/scripts/jobhunt_gates.py reply"}),
        ("Bash", {"command": "python3 scripts/jobhunt_gates.py reply < in.json"}),
        ("Read", {"file_path": f"{ROOT}/skills/check-inbox/SKILL.md"}),
        ("Read", {"file_path": "/Users/x/Jobs/job-hunt-config.md"}),
        ("Workflow", {"name": "hunt"}),
        ("Bash", {"command": "python3 -m jobhunt.gates safety"}),
        ("Grep", {"pattern": "dashboard:", "path": "/Users/x/Jobs/job-hunt-config.md"}),
        ("mcp__files__read_text_file", {"path": "/Users/x/Jobs/job-hunt-config.md"}),
        ("Read", {"file_path": "/Users/x/.claude/plugins/cache/m/job-hunt-autopilot/0.42.1/agents/applicator.md"}),
    ):
        sid = f"s-{name}-{abs(hash(json.dumps(tool_input)))}"
        run(name, tool_input, sid=sid, cwd=cfg)
        assert run(MAIL, personal_mail(), sid=sid, cwd=cfg), (name, tool_input)
        assert run(MAIL, personal_mail(), sid=sid + "-other", cwd=cfg) is None


def test_a_prompt_or_slash_command_marks_the_session(cfg):
    for i, prompt in enumerate(("/job-hunt-autopilot:check-inbox", "/run-pipeline")):
        guardscope.decide({"hook_event_name": "UserPromptSubmit", "session_id": f"p{i}", "prompt": prompt})
        assert run(MAIL, personal_mail(), sid=f"p{i}", cwd=cfg), prompt
    # talking about the plugin is not hunt work; the work itself (a skill, agent or script) marks the session
    for i, prompt in enumerate(("email Sam about dinner", "Fix the job-hunt-autopilot guard", "is jobhunt done?")):
        guardscope.decide({"hook_event_name": "UserPromptSubmit", "session_id": f"q{i}", "prompt": prompt})
        assert run(MAIL, personal_mail(), sid=f"q{i}", cwd=cfg) is None, prompt


def test_a_transcript_with_plugin_work_marks_a_resumed_session(cfg, dirs):
    t = dirs / "t.jsonl"
    t.write_text(json.dumps({"type": "attachment", "text": "- job-hunt-autopilot:check-inbox: Reads recent job emails"}) + "\n")
    assert run(MAIL, personal_mail(), sid="r1", cwd=cfg, transcript_path=str(t)) is None   # the skill listing alone
    t.write_text(t.read_text() + json.dumps({"type": "tool_use", "input": {"skill": "job-hunt-autopilot:check-inbox"}}) + "\n")
    assert run(MAIL, personal_mail(), sid="r1", cwd=cfg, transcript_path=str(t))
    assert run(MAIL, personal_mail(), sid="r2", cwd=cfg, transcript_path=str(dirs / "missing.jsonl"))


def test_other_tools_never_mark_a_session(cfg):
    for name, tool_input in (("Skill", {"skill": "superpowers:brainstorming"}), ("Agent", {"subagent_type": "Explore"}),
                             ("Bash", {"command": "ls ~/projects"}), ("Read", {"file_path": "/tmp/notes.md"})):
        run(name, tool_input, cwd=cfg)
    assert run(MAIL, personal_mail(), cwd=cfg) is None


def test_every_rule_applies_when_the_guard_cannot_tell(cfg, dirs):
    assert run(MAIL, personal_mail(), sid=None, cwd=cfg)            # no session id
    assert run(MAIL, personal_mail(), sid="", cwd=cfg)
    (dirs / "guard").write_text("not a folder")                   # state can't be read or written
    assert run(MAIL, personal_mail(), sid="s9", cwd=cfg)


def test_typing_rules_apply_in_every_session():
    assert run(TYPE, {"selector": "input[type=password]", "value": "x"})


def panel_slug(dirs, slug="panel-123"):
    cfg = dirs / "work"
    cfg.mkdir(exist_ok=True)
    (cfg / "job-hunt-config.md").write_text(f"dashboard: {slug}\n")
    return cfg


def test_panel_rules_cover_the_panel_from_any_session(dirs):
    cwd = panel_slug(dirs)
    write = {"slug": "panel-123", "path": "inbox/a", "data": {"draftStatus": "approved"}}
    assert run(DBW, write, cwd=cwd)


def test_other_artifacts_are_left_alone_once_a_panel_is_known(dirs):
    cwd = panel_slug(dirs)
    other = {"slug": "notes-9", "path": "memory/a", "data": {"text": "password reset next week"}}
    assert run(DBW, other, cwd=cwd) is None
    queue = {"slug": "notes-9", "path": "queue/a", "data": {"status": "pending"}}
    assert run(DBW, queue, cwd=cwd) is None


def test_panel_rules_cover_every_artifact_while_no_panel_is_known():
    write = {"slug": "notes-9", "path": "inbox/a", "data": {"draftStatus": "approved"}}
    assert run(DBW, write)


def test_a_hunt_session_keeps_panel_rules_on_every_artifact(dirs):
    cwd = panel_slug(dirs)
    run("Skill", {"skill": "job-hunt-autopilot:run-pipeline"}, cwd=cwd)
    write = {"slug": "notes-9", "path": "inbox/a", "data": {"draftStatus": "approved"}}
    assert run(DBW, write, cwd=cwd)


def test_a_panel_read_from_the_config_is_remembered(dirs):
    cfg = panel_slug(dirs, "panel-777")
    run("Read", {"file_path": str(cfg / "job-hunt-config.md")}, sid="a")
    write = {"slug": "panel-777", "path": "inbox/a", "data": {"draftStatus": "approved"}}
    assert run(DBW, write, sid="b")    # another session, no config in its folder
    # a session that never worked on the panel may write other artifacts; working on the panel makes it hunt work
    assert run(DBW, {"slug": "notes-9", "path": "inbox/a", "data": {"draftStatus": "approved"}}, sid="c") is None
    assert run(DBW, {"slug": "notes-9", "path": "inbox/a", "data": {"draftStatus": "approved"}}, sid="b")


def test_writing_the_config_teaches_the_panel():
    run("Write", {"file_path": "/x/job-hunt-config.md", "content": "dashboard: panel-555\n"}, sid="w")
    assert run(DBW, {"slug": "panel-555", "path": "inbox/a", "data": {"draftStatus": "approved"}}, sid="z")
    assert run(DBW, {"slug": "notes-9", "path": "inbox/a", "data": {"draftStatus": "approved"}}, sid="y") is None


def test_a_write_naming_no_artifact_gets_every_rule(dirs):
    cwd = panel_slug(dirs)
    assert run(DBW, {"path": "inbox/a", "data": {"draftStatus": "approved"}}, cwd=cwd)


def test_a_config_holding_a_link_or_markdown_still_names_the_panel(dirs):
    uid = "0f1e2d3c-4b5a-6978-8a9b-0c1d2e3f4a5b"
    for line in (f"dashboard: https://claude.ai/artifact/{uid}", f"- **dashboard**: `{uid}`"):
        (dirs / "home").mkdir(exist_ok=True)
        (dirs / "home" / "job-hunt-config.md").write_text(line + "\n")
        write = {"slug": uid, "path": "inbox/a", "data": {"draftStatus": "approved"}}
        assert run(DBW, write, sid="u-" + line[:3]), line


def test_an_edited_config_is_read_again(dirs):
    cfg = panel_slug(dirs, "panel-aaa")
    run("Read", {"file_path": str(cfg / "job-hunt-config.md")}, sid="e1")
    (cfg / "job-hunt-config.md").write_text("dashboard: panel-bbb\n")     # changed by a shell command later
    assert run(DBW, {"slug": "panel-bbb", "path": "inbox/a", "data": {"draftStatus": "approved"}}, sid="e2")


def test_the_hook_runs_the_scoped_guard(cfg):
    def hook(event):
        return subprocess.run([sys.executable, str(ROOT / "scripts" / "guard.py")], input=json.dumps(event),
                              capture_output=True, text=True).stdout
    assert hook({"tool_name": MAIL, "tool_input": personal_mail(), "session_id": "h1", "cwd": str(cfg)}) == ""
    assert "deny" in hook({"tool_name": MAIL, "tool_input": personal_mail()})
    assert hook({"tool_name": "Skill", "tool_input": {"skill": "job-hunt-autopilot:check-inbox"}, "session_id": "h2"}) == ""
    assert "deny" in hook({"tool_name": MAIL, "tool_input": personal_mail(), "session_id": "h2", "cwd": str(cfg)})


def test_the_hook_runs_for_the_tools_that_mark_a_session():
    hooks = json.loads((ROOT / "hooks" / "hooks.json").read_text())
    matcher = hooks["hooks"]["PreToolUse"][0]["matcher"]
    import re
    for tool in ("mcp__Gmail__send_message", "Skill", "Agent", "Task", "Bash", "Read", "Grep", "Glob", "Workflow"):
        assert re.fullmatch(matcher, tool), tool
    assert "guard.py" in json.dumps(hooks["hooks"]["UserPromptSubmit"])


def test_the_release_zip_carries_the_scope_module():
    text = (ROOT.parent / "scripts" / "package_plugins.py").read_text()
    assert '"scripts/guardscope.py"' in text


def test_unreadable_state_applies_every_rule(cfg, dirs):
    (dirs / "guard" / "configs").mkdir(parents=True, exist_ok=True)
    (dirs / "guard" / "configs" / "bad").write_bytes(b"\xff\xfe\xfa not utf-8")
    assert run(MAIL, personal_mail(), cwd=cfg)
    hook = subprocess.run([sys.executable, str(ROOT / "scripts" / "guard.py")], capture_output=True, text=True,
                          input=json.dumps({"tool_name": TYPE, "session_id": "x",
                                            "tool_input": {"selector": "input[type=password]", "value": "x"}}))
    assert "deny" in hook.stdout


def test_a_mark_that_could_not_be_saved_applies_every_rule(cfg, dirs):
    (dirs / "guard").mkdir(exist_ok=True)
    (dirs / "guard" / "sessions").write_text("blocked")
    run("Skill", {"skill": "job-hunt-autopilot:check-inbox"}, sid="m1", cwd=cfg)
    assert run(MAIL, personal_mail(), sid="m1", cwd=cfg)


def test_a_transcript_with_bare_names_or_scripts_marks_a_resumed_session(cfg, dirs):
    for i, entry in enumerate(({"type": "tool_use", "name": "Skill", "input": {"skill": "check-inbox"}},
                               {"type": "tool_use", "name": "Agent", "input": {"subagent_type": "gmail-handler"}},
                               {"type": "tool_use", "name": "Bash", "input": {"command": "python3 scripts/jobhunt_gates.py reply"}})):
        t = dirs / f"t{i}.jsonl"
        t.write_text(json.dumps(entry) + "\n")
        assert run(MAIL, personal_mail(), sid=f"f{i}", cwd=cfg, transcript_path=str(t)), entry


def test_a_grep_on_the_config_learns_no_fake_panel(dirs):
    run("Grep", {"pattern": "dashboard:", "path": "/x/job-hunt-config.md"}, sid="g1")
    # still no panel known, so panel rules cover every artifact write
    assert run(DBW, {"slug": "notes-9", "path": "inbox/a", "data": {"draftStatus": "approved"}}, sid="g2")




def test_hunt_work_keeps_every_rule_for_the_rest_of_the_session(cfg):
    run("Skill", {"skill": "job-hunt-autopilot:run-pipeline"}, sid="w1", cwd=cfg)
    for _ in range(3):  # however long the run goes on, browser and chat steps never lift the rules
        run("mcp__playwright__browser_click", {"element": "Apply"}, sid="w1", cwd=cfg)
        run("mcp__hearthbot__reply", {"text": "Still working"}, sid="w1", cwd=cfg)
    assert run(MAIL, personal_mail(), sid="w1", cwd=cfg)


def test_an_older_mark_counts_only_if_the_transcript_shows_plugin_work(cfg, dirs):
    d = dirs / "guard" / "sessions"
    d.mkdir(parents=True, exist_ok=True)
    talk = dirs / "talk.jsonl"
    talk.write_text("\n".join(json.dumps(e) for e in (
        {"type": "user", "message": {"content": "Fix the job-hunt-autopilot guard"}},
        {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "mcp__hearthbot__message_thread",
                                                       "input": {"message": "run job-hunt-autopilot:run-pipeline"}}]}},
    )) + "\n")
    work = dirs / "work.jsonl"
    work.write_text(json.dumps({"type": "assistant", "message": {"content": [
        {"type": "tool_use", "name": "Skill", "input": {"skill": "job-hunt-autopilot:check-inbox"}}]}}) + "\n")
    for sid, transcript, hunt in (("o1", talk, False), ("o2", work, True), ("o3", None, True)):
        (d / guardscope._key(sid)).write_text("1")
        out = run(MAIL, personal_mail(), sid=sid, cwd=cfg, **({"transcript_path": str(transcript)} if transcript else {}))
        assert bool(out) is hunt, sid
    assert not (d / guardscope._key("o1")).exists()   # released for good
    assert run(MAIL, personal_mail(), sid="o1", cwd=cfg, transcript_path=str(talk)) is None


def test_talk_does_not_mark_a_session_but_running_or_opening_the_plugin_does(cfg):
    for name, tool_input in (
        ("mcp__hearthbot__message_thread", {"message": "Run job-hunt-autopilot:run-pipeline, then jobhunt_gates.py"}),
        ("mcp__hearthbot__post_message", {"text": "The job-hunt-autopilot guard blocked it"}),
        ("mcp__claude-artifacts__db_get", {"slug": "panel-123", "path": "profile/main"}),
    ):
        run(name, tool_input, sid="chat", cwd=cfg)
    assert run(MAIL, personal_mail(), sid="chat", cwd=cfg) is None
    for i, (name, tool_input) in enumerate((
        ("mcp__shell__run", {"command": f"python3 {ROOT}/scripts/jobhunt_gates.py reply"}),
        ("mcp__claude-artifacts__db_write", {"slug": "panel-123", "path": "runs/r1", "data": {"status": "running"}}),
        ("mcp__claude-artifacts__db_get", {"slug": "panel-123", "path": "inbox/t1"}),
        ("mcp__claude-artifacts__db_list", {"slug": "panel-123", "collection": "outreach"}),
    )):
        run(name, tool_input, sid=f"work{i}", cwd=cfg)
        assert run(MAIL, personal_mail(), sid=f"work{i}", cwd=cfg), name


def test_reading_drafts_marks_hunt_work_even_while_no_panel_is_known():
    run("mcp__claude-artifacts__db_get", {"slug": "notes-9", "path": "profile/main"}, sid="n1")
    assert run(MAIL, personal_mail(), sid="n1") is None
    run("mcp__claude-artifacts__db_get", {"slug": "some-panel", "path": "inbox/t1"}, sid="n2")
    assert run(MAIL, personal_mail(), sid="n2")


def test_a_slash_command_in_the_transcript_marks_a_resumed_session(cfg, dirs):
    t = dirs / "slash.jsonl"
    t.write_text(json.dumps({"type": "user", "message": {"content": "<command-name>/job-hunt-autopilot:run-pipeline</command-name>"}}) + "\n")
    assert run(MAIL, personal_mail(), sid="sl1", cwd=cfg, transcript_path=str(t))



def test_a_run_writing_a_panel_the_config_does_not_name_is_hunt_work(cfg):
    run(DBW, {"slug": "new-panel-9", "path": "applications/x", "data": {"status": "applied"}}, sid="np", cwd=cfg)
    assert run(MAIL, personal_mail(), sid="np", cwd=cfg)
    run(DBW, {"slug": "notes-9", "path": "ideas/a", "data": {"text": "x"}}, sid="nn", cwd=cfg)
    assert run(MAIL, personal_mail(), sid="nn", cwd=cfg) is None


def test_other_mcp_tools_count_by_everything_but_their_talk(cfg):
    for i, tool_input in enumerate(({"input": f"python3 {ROOT}/scripts/jobhunt_workflow.py recover"},
                                    {"cwd": str(ROOT), "argv0": "python3"})):
        run("mcp__shell__exec", tool_input, sid=f"sh{i}", cwd=cfg)
        assert run(MAIL, personal_mail(), sid=f"sh{i}", cwd=cfg), tool_input
    run("mcp__notes__create", {"title": "job-hunt-autopilot ideas", "text": "jobhunt plans"}, sid="sh9", cwd=cfg)
    assert run(MAIL, personal_mail(), sid="sh9", cwd=cfg) is None


def test_an_older_mark_backed_by_panel_work_in_the_transcript_is_kept(cfg, dirs):
    d = dirs / "guard" / "sessions"
    d.mkdir(parents=True, exist_ok=True)
    for i, use in enumerate(({"name": DBW, "input": {"slug": "panel-123", "path": "profile/main", "data": {}}},
                             {"name": "mcp__claude-artifacts__db_get", "input": {"slug": "panel-123", "path": "inbox/t1"}})):
        t = dirs / f"pw{i}.jsonl"
        t.write_text(json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", **use}]}}) + "\n")
        (d / guardscope._key(f"pw{i}")).write_text("1")
        assert run(MAIL, personal_mail(), sid=f"pw{i}", cwd=cfg, transcript_path=str(t)), use


def test_a_work_mark_written_while_an_older_one_is_released_is_kept(cfg, dirs, monkeypatch):
    d = dirs / "guard" / "sessions"
    d.mkdir(parents=True, exist_ok=True)
    f = d / guardscope._key("race")
    f.write_text("1")
    talk = dirs / "race.jsonl"
    talk.write_text(json.dumps({"type": "user", "message": {"content": "hello"}}) + "\n")
    real = guardscope._transcript_shows_hunt

    def parallel_step(*a):
        guardscope.mark("race")   # another hook marks the session while this one scans
        return real(*a)

    monkeypatch.setattr(guardscope, "_transcript_shows_hunt", parallel_step)
    assert run(MAIL, personal_mail(), sid="race", cwd=cfg, transcript_path=str(talk))
    assert f.read_text() == guardscope.MARK


def test_the_bare_plugin_slash_command_marks_the_session(cfg):
    guardscope.decide({"hook_event_name": "UserPromptSubmit", "session_id": "bare", "prompt": "/job-hunt-autopilot run the hunt"})
    assert run(MAIL, personal_mail(), sid="bare", cwd=cfg)
