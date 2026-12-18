import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from jobhunt.gates.safety import SafetyInput, safety_gate
from jobhunt.workflow import RecoverInput, recover

ROOT = (Path(__file__).resolve().parents[1] / "plugin")
sys.path.insert(0, str(ROOT / "scripts"))
import guardlib  # noqa: E402

NOW = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)


def ago(minutes):
    return (NOW - timedelta(minutes=minutes)).isoformat()


# upload approval is tied to one resume version

def up(**kw):
    return safety_gate(SafetyInput(action="upload_file", **kw))


def test_upload_needs_some_approval():
    assert not up().allow
    assert up(user_approved=True).allow


def test_upload_allowed_for_the_approved_version_only():
    assert up(file_version="abc", approved_version="abc").allow
    r = up(file_version="new", approved_version="abc")
    assert not r.allow and "changed" in r.reasons[0]
    assert not up(approved_version="abc").allow  # unknown version
    assert not up(file_version="abc", approved_version="abc", tailor_allowed=False).allow
    assert up(file_version="abc", approved_version="abc", tailor_allowed=True).allow


def test_chat_approval_still_covers_one_upload():
    assert up(user_approved=True, file_version="new", approved_version="abc").allow


@pytest.mark.parametrize("payload", [
    {"path": "profile/main", "data": {"uploadApproval": {"version": "abc"}}},
    {"docs": [{"path": "profile/main", "data": {"uploadApproval": {"version": "abc"}}}]},
])
def test_guard_blocks_claude_writing_upload_approval(payload):
    assert guardlib.check_tool("mcp__claude-artifacts__db_write", payload)


def test_guard_allows_recording_the_resume_version():
    payload = {"path": "profile/main", "data": {"baseResumeVersion": {"version": "abc", "name": "cv.pdf"}}}
    assert guardlib.check_tool("mcp__claude-artifacts__db_write", payload) is None


# recovering from a lane that stopped

def lane(lane_id, minutes, stage=None, key="", queue_id=None, restarts=0, run="r1", platform="Naukri"):
    d = {"id": f"{run}_{lane_id}", "runId": run, "laneId": lane_id, "platform": platform,
         "status": "running", "startedAt": ago(90), "heartbeatAt": ago(minutes), "restarts": restarts}
    if stage:
        d["currentJob"] = {"key": key, "stage": stage, "queueId": queue_id}
    return d


RUN = {"id": "r1", "startedAt": ago(90), "status": "running"}


def test_live_lane_is_left_alone():
    out = recover(RecoverInput(now=NOW, runs=[RUN], lanes=[lane("l1", 5, "apply", "acme-ai")],
                               claims=[{"id": "r1_acme-ai", "runId": "r1", "laneId": "l1"}]))
    assert out.crashed_lanes == [] and out.release_claims == [] and out.reasons == ["nothing to recover"]


def test_stale_lane_frees_pre_submit_claims_and_restarts_once():
    claims = [{"id": "r1_acme-ai", "runId": "r1", "laneId": "l1"}, {"id": "r1_beta-ml", "runId": "r1", "laneId": "l1"},
              {"id": "r1_gamma-ai", "runId": "r1", "laneId": "l2"}]
    out = recover(RecoverInput(now=NOW, runs=[RUN], lanes=[lane("l1", 45, "apply", "acme-ai"), lane("l2", 2)], claims=claims))
    assert out.crashed_lanes == ["r1_l1"]
    assert sorted(out.release_claims) == ["r1_acme-ai", "r1_beta-ml"]
    assert out.restart == [{"platform": "Naukri", "runId": "r1", "laneId": "l1", "restarts": 1}]
    again = recover(RecoverInput(now=NOW, runs=[RUN], lanes=[lane("l1", 45, "apply", "acme-ai", restarts=1)]))
    assert again.restart == []


def test_post_submit_job_keeps_its_claim_and_is_verified():
    claims = [{"id": "r1_acme-ai", "runId": "r1", "laneId": "l1"}]
    queue = [{"id": "q1", "status": "in_progress", "laneId": "l1", "startedAt": ago(50), "routeTo": "LinkedIn"}]
    out = recover(RecoverInput(now=NOW, runs=[RUN], lanes=[lane("l1", 45, "verify", "acme-ai", "q1")], claims=claims, queue=queue))
    assert out.keep_claims == ["r1_acme-ai"] and out.release_claims == []
    assert out.verify[0]["key"] == "acme-ai"
    # routeTo is cleared, so the next plan does not apply again before the verifier has looked.
    assert out.queue_updates == [{"id": "q1", "status": "blocked", "routeTo": "", "result": out.queue_updates[0]["result"]}]
    assert "check the platform" in out.queue_updates[0]["result"]


def test_lane_of_a_finished_run_is_crashed_without_restart():
    run = {"id": "r1", "startedAt": ago(90), "status": "aborted"}
    out = recover(RecoverInput(now=NOW, runs=[run], lanes=[lane("l1", 1, "tailor", "acme-ai")]))
    assert out.crashed_lanes == ["r1_l1"] and out.restart == []


def test_stuck_queue_items_are_reset_or_failed_or_marked_applied():
    queue = [
        {"id": "q1", "status": "in_progress", "startedAt": ago(300)},
        {"id": "q2", "status": "in_progress", "startedAt": ago(300), "retries": 2},
        {"id": "q3", "status": "in_progress", "startedAt": ago(300), "applicationId": "a3"},
        {"id": "q4", "status": "in_progress", "startedAt": ago(3)},
        {"id": "q5", "status": "in_progress", "laneId": "l2", "startedAt": ago(300)},
        {"id": "q6", "status": "pending"},
    ]
    out = recover(RecoverInput(now=NOW, runs=[RUN], lanes=[lane("l2", 1)], queue=queue, applied_ids=["a3"], max_retries=3))
    by = {u["id"]: u for u in out.queue_updates}
    # Not pending: only the user writes that. Blocked with routeTo is taken again by the next plan.
    assert by["q1"]["status"] == "blocked" and by["q1"]["retries"] == 1 and by["q1"]["routeTo"] == "Company site"
    assert by["q2"]["status"] == "failed"
    assert by["q3"]["status"] == "applied"
    assert set(by) == {"q1", "q2", "q3"}


def test_recover_cli():
    data = {"now": NOW.isoformat(), "runs": [RUN], "lanes": [lane("l1", 60, "apply", "acme-ai")]}
    r = subprocess.run([sys.executable, str(ROOT / "scripts/jobhunt_workflow.py"), "recover"], input=json.dumps(data),
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout)["crashed_lanes"] == ["r1_l1"]


def test_stuck_routed_queue_item_goes_back_to_its_platform():
    queue = [{"id": "q1", "status": "in_progress", "startedAt": ago(300), "routeTo": "LinkedIn"}]
    out = recover(RecoverInput(now=NOW, runs=[RUN], lanes=[], queue=queue, max_retries=3))
    assert out.queue_updates[0]["status"] == "blocked" and out.queue_updates[0]["routeTo"] == "LinkedIn"
