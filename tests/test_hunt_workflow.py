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
        "  if (opts.label === 'pre-work') return { stop: false, runId: 'r1', discover: true, explore: ['web_crawler'],\n"
        "    waves: [['LinkedIn', 'Naukri'], ['Company site']],\n"
        "    lanes: [{ platform: 'LinkedIn', input: {} }, { platform: 'Naukri', input: {} }, { platform: 'Company site', input: {} }] };\n"
        "  if (opts.label === 'triage') return { companySite: [{ link: 'https://jobs.example.com/1' }], byPlatform: {} };\n"
        "  if (opts.label === 'record and report') return globalThis.REPORT;\n"
        "  return { ok: true };\n"
        "};\n"
        "const prompts = {};\n"
        "const run = async () => {\n" + body + "\n};\n"
        "const out = await run();\n"
        "console.log(JSON.stringify({ out, calls }));\n"
    )
    src = harness.read_text().replace("  calls.push(opts.label);\n", "  calls.push(opts.label); prompts[opts.label] = prompt;\n", 1)
    harness.write_text("globalThis.REPORT = 'report';\n" + src.replace("JSON.stringify({ out, calls })", "JSON.stringify({ out, calls, prompts })"))
    p = subprocess.run(["node", str(harness)], capture_output=True, text=True, timeout=30)
    assert p.returncode == 0, p.stderr
    res = json.loads(p.stdout.strip().splitlines()[-1])
    assert res["out"] == "report"
    assert res["calls"] == ["pre-work", "job-crawler", "triage", "lock", "LinkedIn", "Naukri", "lock", "Company site", "lock", "record and report"]
    for label in ("job-crawler", "triage", "lock", "record and report"):
        assert "keep the run lock alive" in res["prompts"][label] and "runId is r1" in res["prompts"][label]
    lost = harness.read_text().replace("  return { ok: true };", "  if (opts.label === 'lock') return { held: calls.filter(c => c === 'lock').length < 2 };\n  return { ok: true };", 1)
    (tmp_path / "lost.mjs").write_text(lost)
    p = subprocess.run(["node", str(tmp_path / "lost.mjs")], capture_output=True, text=True, timeout=30)
    res = json.loads(p.stdout.strip().splitlines()[-1])
    assert res["calls"] == ["pre-work", "job-crawler", "triage", "lock", "LinkedIn", "Naukri", "lock", "record and report"]
    rec = res["prompts"]["record and report"]
    assert "Another run took over the run lock" in rec and "Finish recording all the same" in rec
    assert "keep the run lock alive" not in rec and "leave the run lock as it is" in rec
    assert "lanes after that point were not started" in rec
    # Lost only at the check after the last wave: every lane ran, so the report must not say lanes were skipped.
    late = harness.read_text().replace("  return { ok: true };", "  if (opts.label === 'lock') return { held: calls.filter(c => c === 'lock').length < 3 };\n  return { ok: true };", 1)
    (tmp_path / "late.mjs").write_text(late)
    p = subprocess.run(["node", str(tmp_path / "late.mjs")], capture_output=True, text=True, timeout=30)
    res = json.loads(p.stdout.strip().splitlines()[-1])
    assert res["calls"][-2:] == ["Company site", "lock"] or res["calls"][-3:-1] == ["Company site", "lock"]
    rec = res["prompts"]["record and report"]
    assert "not started" not in rec and "after every lane had finished" in rec
    # A lock that is missing or released (no other run named) is not reported as taken over by another run.
    gone = harness.read_text().replace("  return { ok: true };", "  if (opts.label === 'lock') return { held: false, other: false };\n  return { ok: true };", 1)
    (tmp_path / "gone.mjs").write_text(gone)
    p = subprocess.run(["node", str(tmp_path / "gone.mjs")], capture_output=True, text=True, timeout=30)
    rec = json.loads(p.stdout.strip().splitlines()[-1])["prompts"]["record and report"]
    assert "Another run took over" not in rec and "missing or released" in rec
    # A lock check that returns nothing twice is treated as lost, and no lane starts.
    blank = harness.read_text().replace("  return { ok: true };", "  if (opts.label === 'lock') return null;\n  return { ok: true };", 1)
    (tmp_path / "blank.mjs").write_text(blank)
    p = subprocess.run(["node", str(tmp_path / "blank.mjs")], capture_output=True, text=True, timeout=30)
    res = json.loads(p.stdout.strip().splitlines()[-1])
    assert res["calls"] == ["pre-work", "job-crawler", "triage", "lock", "lock", "record and report"]
    rec = res["prompts"]["record and report"]
    assert "could not be checked" in rec and "only when lock/run holds run r1" in rec
    harness.write_text(harness.read_text().replace("globalThis.REPORT = 'report';", "globalThis.REPORT = null;", 1))
    p = subprocess.run(["node", str(harness)], capture_output=True, text=True, timeout=30)
    res = json.loads(p.stdout.strip().splitlines()[-1])
    assert res["calls"][-2:] == ["record and report", "release lock"]
    assert "only when lock/run holds run r1" in res["prompts"]["release lock"]
    assert res["out"].startswith("The lanes finished but recording stopped.")
