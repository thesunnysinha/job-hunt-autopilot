import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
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
    assert names == {"job-crawler", "explorer", "platform-runner"}
    for n in names | {"reporter", "fit-triager", "link-validator"}:
        assert (ROOT / "agents" / f"{n}.md").exists(), n
    assert "job-hunt-autopilot:run-pipeline" in source()


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_script_parses_and_runs_with_fake_agents(tmp_path):
    body = source().replace("export const meta", "const meta", 1)
    harness = tmp_path / "h.mjs"
    harness.write_text(
        "const calls = [];\n"
        "globalThis.phase = () => {}; globalThis.log = () => {};\n"
        "globalThis.args = { trigger: 'scheduled' };\n"
        "globalThis.agent = async (prompt, opts) => {\n"
        "  calls.push(opts.label);\n"
        "  if (opts.label === 'pre-work') return { stop: false, runId: 'r1', discover: true, explore: ['web_crawler'], companySiteDiscover: true, queueLanes: [],\n"
        "    waves: [['LinkedIn', 'Naukri'], ['Company site']],\n"
        "    lanes: [{ platform: 'LinkedIn', input: {} }, { platform: 'Naukri', input: {} }, { platform: 'Company site', input: {} }] };\n"
        "  if (opts.label === 'triage') return { companySite: [{ link: 'https://jobs.example.com/1' }], byPlatform: {} };\n"
        "  if (opts.label === 'record and report') return 'report';\n"
        "  return { ok: true };\n"
        "};\n"
        "const run = async () => {\n" + body + "\n};\n"
        "const out = await run();\n"
        "console.log(JSON.stringify({ out, calls }));\n"
    )
    p = subprocess.run(["node", str(harness)], capture_output=True, text=True, timeout=30)
    assert p.returncode == 0, p.stderr
    res = json.loads(p.stdout.strip().splitlines()[-1])
    assert res["out"] == "report"
    assert res["calls"] == ["pre-work", "job-crawler", "triage", "LinkedIn", "Naukri", "Company site", "record and report"]


def _run_with(tmp_path, prework, lane_results=None):
    body = source().replace("export const meta", "const meta", 1)
    harness = tmp_path / "q.mjs"
    harness.write_text(
        "const calls = []; const inputs = {};\n"
        "globalThis.phase = () => {}; globalThis.log = () => {};\n"
        "globalThis.args = { trigger: 'scheduled' };\n"
        "globalThis.agent = async (prompt, opts) => {\n"
        "  calls.push(opts.label);\n"
        "  const m = prompt.match(/Input \\(JSON\\): (\\{.*\\})$/m); if (m) inputs[opts.label] = JSON.parse(m[1]);\n"
        f"  if (opts.label === 'pre-work') return {json.dumps(prework)};\n"
        "  if (opts.label === 'triage') { inputs.triagePrompt = prompt; return { companySite: [{ link: 'https://jobs.example.com/1' }], byPlatform: { Naukri: [{ link: 'n' }] } }; }\n"
        "  if (opts.label === 'record and report') { inputs.record = prompt; return 'report'; }\n"
        f"  const fixed = {json.dumps(lane_results or {})};\n"
        "  if (opts.label in fixed) { if (fixed[opts.label] === 'throw') throw new Error('lane broke'); if (fixed[opts.label] === 'stall') throw new Error('agent stalled after 3600000 ms'); return fixed[opts.label]; }\n"
        "  return { ok: true };\n"
        "};\n"
        "const run = async () => {\n" + body + "\n};\n"
        "const out = await run();\n"
        "console.log(JSON.stringify({ out, calls, inputs }));\n"
    )
    p = subprocess.run(["node", str(harness)], capture_output=True, text=True, timeout=30)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout.strip().splitlines()[-1])


BASE = {"stop": False, "runId": "r1", "discover": True, "explore": ["web_crawler"],
        "waves": [["Naukri", "Company site"]],
        "lanes": [{"platform": "Naukri", "input": {"queue": ["q1"]}}, {"platform": "Company site", "input": {"queue": ["q2"]}}]}


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_queue_lanes_start_before_discovery_and_are_not_taken_twice(tmp_path):
    res = _run_with(tmp_path, {**BASE, "queueLanes": ["Naukri", "Company site"], "companySiteDiscover": True})
    c = res["calls"]
    assert c.index("Naukri queue") < c.index("job-crawler") and c.index("Company site queue") < c.index("job-crawler")
    assert res["inputs"]["Naukri queue"]["queueOnly"] is True and res["inputs"]["Naukri queue"]["discoveredJobs"] == []
    assert res["inputs"]["Naukri"]["queueDone"] is True and res["inputs"]["Naukri"]["discoveredJobs"] == [{"link": "n"}]
    assert res["inputs"]["Company site"]["queueDone"] is True and len(res["inputs"]["Company site"]["discoveredJobs"]) == 1


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_company_site_lane_for_queue_only_gets_no_discovered_jobs(tmp_path):
    res = _run_with(tmp_path, {**BASE, "queueLanes": ["Company site"], "companySiteDiscover": False})
    assert "Company site queue" in res["calls"] and "Company site" not in res["calls"]
    res = _run_with(tmp_path, {**BASE, "discover": False, "queueLanes": ["Company site"]})
    assert res["inputs"]["Company site"]["discoveredJobs"] == [] and "queueDone" not in res["inputs"]["Company site"]


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_lane_signed_out_in_queue_pass_is_not_started_again_and_record_gets_one_row(tmp_path):
    body = dict(BASE, queueLanes=["Naukri"], companySiteDiscover=True)
    res = _run_with(tmp_path, body, {"Naukri queue": {"status": "login_needed"}})
    assert res["calls"].count("Naukri queue") == 1 and "Naukri" not in res["calls"]
    res = _run_with(tmp_path, body, {"Naukri queue": {"status": "done", "n": 1}, "Naukri": {"status": "done", "n": 2}})
    assert res["calls"].count("Naukri") == 1
    rows = json.loads(re.search(r"Lane results \(JSON\): (\[.*\])", res["inputs"]["record"]).group(1))
    assert [r["platform"] for r in rows].count("Naukri") == 1
    assert [r for r in rows if r["platform"] == "Naukri"][0]["queuePass"] == {"status": "done", "n": 1}


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_second_pass_keeps_chrome_skips_rested_site_and_runs_after_a_failed_queue_pass(tmp_path):
    body = dict(BASE, queueLanes=["Naukri"], companySiteDiscover=True)
    res = _run_with(tmp_path, body, {"Naukri queue": {"status": "done", "browser": "chrome"}})
    assert res["inputs"]["Naukri"]["browser"] == "chrome" and res["inputs"]["Naukri"]["queueDone"] is True
    res = _run_with(tmp_path, body, {"Naukri queue": {"status": "done", "rested_until": "2026-12-13T12:00:00Z"}})
    assert "Naukri" not in res["calls"]
    res = _run_with(tmp_path, body, {"Naukri queue": {"status": "failed"}})
    assert "Naukri" in res["calls"]


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_triage_saves_external_jobs_as_leads_when_company_lane_is_queue_only(tmp_path):
    res = _run_with(tmp_path, dict(BASE, queueLanes=["Company site"], companySiteDiscover=False))
    assert "as a leads doc with status" in res["inputs"]["triagePrompt"]
    res = _run_with(tmp_path, dict(BASE, queueLanes=["Company site"], companySiteDiscover=True))
    assert "as a leads doc with status" not in res["inputs"]["triagePrompt"]


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_a_queue_lane_that_throws_does_not_stop_the_run(tmp_path):
    res = _run_with(tmp_path, dict(BASE, queueLanes=["Naukri"], companySiteDiscover=True), {"Naukri queue": "throw"})
    assert res["out"] == "report" and "triage" in res["calls"] and "record and report" in res["calls"]
    assert "Naukri" in res["calls"] and "queueDone" not in res["inputs"]["Naukri"]
    assert "lane broke" in res["inputs"]["record"]


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_a_queue_lane_that_stalls_is_not_started_again(tmp_path):
    res = _run_with(tmp_path, dict(BASE, queueLanes=["Naukri"], companySiteDiscover=True), {"Naukri queue": "stall"})
    assert res["out"] == "report" and "Naukri" not in res["calls"]
