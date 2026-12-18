import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = (Path(__file__).resolve().parents[1] / "plugin")
SCRIPT = ROOT / "workflows" / "hunt.js"


def source():
    return SCRIPT.read_text()


def test_meta_is_first_plain_literal():
    src = source()
    first = re.sub(r"^\s+", "", src)
    assert first.startswith("export const meta = {")
    block = src[src.index("{"):src.index("\n}\n") + 2]
    assert "name: 'hunt'" in block and "description:" in block
    assert not re.search(r"\.\.\.|\$\{|\(", block.split("description:")[0]), "meta must be literal values only"


def test_no_banned_calls():
    src = source()
    for banned in ("Date.now(", "Math.random(", "new Date()", "import(", "require("):
        assert banned not in src, banned


def test_agents_it_names_exist():
    names = set(re.findall(r"asAgent\('([a-z-]+)'", source()))
    assert names == {"job-crawler", "explorer", "platform-runner", "run-checker"}
    for n in names | {"reporter", "fit-triager", "link-validator"}:
        assert (ROOT / "agents" / f"{n}.md").exists(), n
    assert "job-hunt-autopilot:run-pipeline" in source()


def run_harness(tmp_path, plan_js, record_js="'report'", check_js="{ status: 'warn', findings: [{ id: 'x', severity: 'warn', message: 'Lane slow.', for: 'claude' }, { id: 'y', severity: 'fail', message: 'Task disabled.', for: 'user', fix: 'Turn it on.' }, { id: 'z', severity: 'info', message: 'fine' }], user_actions: ['Turn on the schedule'] }", lock_js=None):
    body = source().replace("export const meta", "const meta", 1)
    harness = tmp_path / "h.mjs"
    harness.write_text(
        "const calls = []; const prompts = {};\n"
        "globalThis.phase = () => {}; globalThis.log = () => {};\n"
        "globalThis.args = { trigger: 'scheduled' };\n"
        "globalThis.agent = async (prompt, opts) => {\n"
        "  calls.push(opts.label); prompts[opts.label] = prompt;\n"
        f"  if (opts.label === 'pre-work') return {plan_js};\n"
        "  if (opts.label === 'triage') return { companySite: [{ link: 'https://jobs.example.com/1' }], byPlatform: {} };\n"
        f"  if (opts.label === 'record and report') return {record_js};\n"
        f"  if (opts.label === 'run check') return {check_js};\n"
        + (f"  if (opts.label === 'lock') return {lock_js};\n" if lock_js else "")
        + "  return { ok: true };\n"
        "};\n"
        "const run = async () => {\n" + body + "\n};\n"
        "const out = await run();\n"
        "console.log(JSON.stringify({ out, calls, prompts }));\n"
    )
    p = subprocess.run(["node", str(harness)], capture_output=True, text=True, timeout=30)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout.strip().splitlines()[-1])


FULL_PLAN = ("{ stop: false, runId: 'r1', slug: 'jh-panel', discover: true, explore: ['web_crawler'], waves: [['LinkedIn', 'Naukri'], ['Company site']], "
             "lanes: [{ platform: 'LinkedIn', input: {} }, { platform: 'Naukri', input: {} }, { platform: 'Company site', input: {} }] }")
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="node not installed")


@needs_node
def test_script_parses_and_runs_with_fake_agents(tmp_path):
    res = run_harness(tmp_path, FULL_PLAN)
    assert res["calls"] == ["pre-work", "job-crawler", "triage", "lock", "LinkedIn", "Naukri", "lock", "Company site", "lock", "record and report", "run check", "release lock"]
    out = res["out"]
    assert out.startswith("Run check: warn.\n- For you: Turn on the schedule\n- fail: Task disabled. Fix: Turn it on.\n- warn: Lane slow.")
    assert "fine" not in out and out.endswith("\n\nreport")
    assert "Check only the run with id r1." in res["prompts"]["run check"]
    assert '"final":true' in res["prompts"]["run check"] and "unfinished" not in res["prompts"]["run check"]
    assert "Do not start the run-checker" in res["prompts"]["record and report"]


@needs_node
def test_run_check_fails_when_recording_stops(tmp_path):
    res = run_harness(tmp_path, FULL_PLAN, record_js="null", check_js="{ status: 'pass', findings: [] }")
    assert res["calls"][-3:] == ["record and report", "run check", "release lock"]
    assert "How the run ended: the lanes finished but recording stopped." in res["prompts"]["run check"]
    assert '"final":true' in res["prompts"]["run check"] and '"slug":"jh-panel"' in res["prompts"]["run check"]
    assert '"unfinished":"the lanes finished but recording stopped"' in res["prompts"]["run check"]
    assert res["out"].startswith("Run check: fail.\n- fail: The run did not finish: the lanes finished but recording stopped. Fix: Run it again with Run now; what it saved is kept.")
    assert res["out"].count("did not finish") == 1
    dup = "{ status: 'warn', findings: [{ id: 'run_complete', severity: 'fail', message: 'Still running.' }] }"
    res = run_harness(tmp_path, FULL_PLAN, record_js="null", check_js=dup)
    assert res["out"].startswith("Run check: fail.\n- fail: Still running. Fix: Run it again with Run now; what it saved is kept.\n\n")
    assert 'back to status "running"' not in res["prompts"]["record and report"]
    assert res["out"].endswith("The lanes finished but recording stopped; what the lanes saved is kept, and the run check above says what to do next.")
    own = "{ status: 'fail', findings: [{ id: 'run_complete', severity: 'fail', message: 'Stopped.', fix: 'Run it again with Run now.' }] }"
    res = run_harness(tmp_path, FULL_PLAN, record_js="null", check_js=own)
    assert res["out"].startswith("Run check: fail.\n- fail: Stopped. Fix: Run it again with Run now.\n\n")
    res = run_harness(tmp_path, FULL_PLAN, record_js="null", check_js="null")
    assert res["out"].startswith("Run check: fail.\n- fail: The run did not finish: the lanes finished but recording stopped, and the check did not finish either.")
    assert "check run r1" in res["out"].split("\n\n")[0]
    res = run_harness(tmp_path, FULL_PLAN, check_js="null")
    assert res["out"].startswith("Run check: it did not finish")


@needs_node
def test_no_run_id_checks_nothing(tmp_path):
    res = run_harness(tmp_path, "null")
    assert res["calls"] == ["pre-work"]
    assert res["out"].startswith("Run check: fail.\n- fail: The run has no run id") and "stopped before planning" in res["out"]
    res = run_harness(tmp_path, "{ stop: false, runId: '', waves: [['LinkedIn']], lanes: [{ platform: 'LinkedIn', input: {} }], discover: false }")
    assert res["calls"] == ["pre-work"]
    assert "no lane was started" in res["out"]


@needs_node
def test_stop_checks_only_a_recorded_run(tmp_path):
    res = run_harness(tmp_path, "{ stop: true, deliberate: true, stopReason: 'the run period ended', runId: '', waves: [], lanes: [], discover: false }")
    assert res["calls"] == ["pre-work"]
    assert res["out"] == "The hunt did not run: the run period ended. No run was recorded, so there was nothing to check."
    res = run_harness(tmp_path, "{ stop: true, deliberate: true, stopReason: 'paused', runId: 'r9', slug: 'jh-panel', waves: [], lanes: [], discover: false }", check_js="{ status: 'pass', findings: [{ id: 'skipped', severity: 'info', message: 'paused' }] }")
    assert res["calls"] == ["pre-work", "run check"]
    assert res["out"] == "Run check: pass.\n\nThe hunt did not run: paused."
    assert '"final":false' in res["prompts"]["run check"] and "unfinished" not in res["prompts"]["run check"]
    assert '"stopped":"paused"' in res["prompts"]["run check"]
    assert 'status "skipped"' in res["prompts"]["pre-work"] and "run-checker: this workflow starts them" in res["prompts"]["pre-work"]


@needs_node
def test_failed_stop_is_checked_as_unfinished(tmp_path):
    res = run_harness(tmp_path, "{ stop: true, stopReason: 'platform sync failed', runId: 'r9', slug: 'jh-panel', waves: [], lanes: [], discover: false }", check_js="{ status: 'pass', findings: [] }")
    assert res["calls"] == ["pre-work", "run check"]
    assert '"final":true' in res["prompts"]["run check"] and '"stopped":' not in res["prompts"]["run check"]
    assert '"unfinished":"the pre-work stopped (platform sync failed)"' in res["prompts"]["run check"]
    assert res["out"].startswith("Run check: fail.\n- fail: The run did not finish: the pre-work stopped (platform sync failed).")
    assert '"" when you wrote no runs doc' in res["prompts"]["pre-work"]


@needs_node
def test_no_slug_or_failed_early_stop_is_not_checked(tmp_path):
    res = run_harness(tmp_path, "{ stop: true, deliberate: false, stopReason: 'upgrade failed', runId: '', slug: '', waves: [], lanes: [], discover: false }")
    assert res["calls"] == ["pre-work"]
    assert res["out"].startswith("Run check: fail.\n- fail: The run has no run id") and "upgrade failed" in res["out"]
    res = run_harness(tmp_path, "{ stop: true, deliberate: true, stopReason: 'paused', runId: 'r9', slug: '', waves: [], lanes: [], discover: false }")
    assert res["calls"] == ["pre-work"]
    assert res["out"].startswith("Run check: not run.\n- The pre-work did not return the panel slug, so run r9 could not be checked.")
    res = run_harness(tmp_path, "{ stop: true, deliberate: false, stopReason: 'sync failed', runId: 'r9', slug: '', waves: [], lanes: [], discover: false }")
    assert res["out"].startswith("Run check: fail.\n- fail: The run did not finish: the pre-work stopped (sync failed).")


@needs_node
def test_missing_slug_stops_before_lanes(tmp_path):
    res = run_harness(tmp_path, FULL_PLAN.replace("slug: 'jh-panel'", "slug: ''"))
    # The pre-work took the lock, so it is released at once and a relaunch is not refused.
    assert res["calls"] == ["pre-work", "release lock"]
    assert "only when lock/run holds run r1" in res["prompts"]["release lock"]
    assert 'release the run lock first' in res["prompts"]["pre-work"] and "never another run's" in res["prompts"]["pre-work"]
    assert res["out"].startswith("Run check: fail.\n- fail: The run did not finish: the pre-work returned no panel slug.")
    assert "no lane was started" in res["out"]



LOCK_PLAN = FULL_PLAN


@needs_node
def test_lanes_keep_the_lock_and_release_it_after_the_check(tmp_path):
    res = run_harness(tmp_path, LOCK_PLAN)
    for label in ("job-crawler", "triage", "lock", "record and report"):
        assert "keep the run lock alive" in res["prompts"][label] and "runId is r1" in res["prompts"][label]
    rec = res["prompts"]["record and report"]
    assert "Do not release the run lock: this workflow releases it after the run check" in rec
    assert "only when lock/run holds run r1" in res["prompts"]["release lock"]


@needs_node
def test_lock_taken_over_skips_later_lanes_and_keeps_the_lock(tmp_path):
    res = run_harness(tmp_path, LOCK_PLAN, lock_js="{ held: calls.filter(c => c === 'lock').length < 2 }")
    assert res["calls"] == ["pre-work", "job-crawler", "triage", "lock", "LinkedIn", "Naukri", "lock", "record and report", "run check"]
    rec = res["prompts"]["record and report"]
    assert "Another run took over the run lock" in rec and "Finish recording all the same" in rec
    assert "keep the run lock alive" not in rec and "Leave the run lock as it is" in rec
    assert "lanes after that point were not started" in rec
    # Lost only at the check after the last wave: every lane ran, so the report must not say lanes were skipped.
    res = run_harness(tmp_path, LOCK_PLAN, lock_js="{ held: calls.filter(c => c === 'lock').length < 3 }")
    rec = res["prompts"]["record and report"]
    assert "not started" not in rec and "after every lane had finished" in rec
    assert res["calls"][-2:] == ["record and report", "run check"]


@needs_node
def test_lock_gone_or_unchecked_is_released_after_the_check(tmp_path):
    res = run_harness(tmp_path, LOCK_PLAN, lock_js="{ held: false, other: false }")
    rec = res["prompts"]["record and report"]
    assert "Another run took over" not in rec and "missing or released" in rec
    assert res["calls"][-2:] == ["run check", "release lock"]
    # A lock check that returns nothing twice is treated as lost, and no lane starts.
    res = run_harness(tmp_path, LOCK_PLAN, lock_js="null")
    assert res["calls"] == ["pre-work", "job-crawler", "triage", "lock", "lock", "record and report", "run check", "release lock"]
    assert "could not be checked" in res["prompts"]["record and report"]
    assert "only when lock/run holds run r1" in res["prompts"]["release lock"]


@needs_node
def test_lock_held_by_another_run_stops_with_nothing_to_check(tmp_path):
    res = run_harness(tmp_path, "{ stop: true, deliberate: true, stopReason: 'another run is in progress', runId: '', slug: 'jh-panel', waves: [], lanes: [], discover: false }")
    assert res["calls"] == ["pre-work"]
    assert res["out"] == "The hunt did not run: another run is in progress. No run was recorded, so there was nothing to check."
    pre = res["prompts"]["pre-work"]
    assert "needs redeploying" in pre and 'deliberate true and runId ""' in pre and "not yours to release" in pre


@needs_node
def test_deliberate_stop_whose_doc_is_not_skipped_is_checked_as_unfinished(tmp_path):
    # The pre-work said it stopped on purpose but left its runs doc running: the check finds no skipped run, so the
    # run is checked again as one that did not finish, which closes it instead of leaving it "running".
    plan = "{ stop: true, deliberate: true, stopReason: 'paused', runId: 'r9', slug: 'jh-panel', waves: [], lanes: [], discover: false }"
    check = "(calls.filter(c => c === 'run check').length === 1 ? { status: 'pass', findings: [] } : { status: 'fail', findings: [{ id: 'run_complete', severity: 'fail', message: 'Stopped.' }] })"
    res = run_harness(tmp_path, plan, check_js=check)
    assert res["calls"] == ["pre-work", "run check", "run check"]
    second = res["prompts"]["run check"]
    assert '"final":true' in second and '"unfinished":' in second and "not marked skipped" in second
    assert res["out"].startswith("Run check: fail.")
