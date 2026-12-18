import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "plugin" / "scripts" / "jobhunt_workflow.py"
NOW = "2026-12-14T10:00:00Z"


def _lock(d):
    r = subprocess.run([sys.executable, str(SCRIPT), "lock"], input=json.dumps(d), capture_output=True, text=True)
    return r.returncode, json.loads(r.stdout)


def _held(**kw):
    lock = {"runId": "r1", "acquiredAt": "2026-12-14T09:30:00Z", "heartbeatAt": "2026-12-14T09:50:00Z"}
    return {"now": NOW, "run_id": "r2", "lock": lock, **kw}


def test_free_lock_is_taken():
    code, out = _lock({"now": NOW, "run_id": "r2"})
    assert code == 0 and out["take"] is True and out["stale"] is False
    assert out["write"]["runId"] == "r2" and out["write"]["acquiredAt"].startswith("2026-12-14T10:00")


def test_live_holder_keeps_the_lock():
    out = _lock(_held(holder={"status": "running"}))[1]
    assert out["take"] is False and "r1 is in progress" in out["reason"] and out["write"] is None


def test_own_lock_is_refreshed_not_restarted():
    out = _lock({**_held(), "run_id": "r1"})[1]
    assert out["take"] is True and out["mine"] is True
    assert out["write"]["acquiredAt"].startswith("2026-12-14T09:30") and out["write"]["heartbeatAt"].startswith("2026-12-14T10:00")


def test_ended_holder_gives_up_the_lock():
    d = _held(holder={"status": "done", "finishedAt": "2026-12-14T09:20:00Z"})
    d["lock"]["heartbeatAt"] = "2026-12-14T09:20:00Z"
    d["lock"]["acquiredAt"] = "2026-12-14T09:00:00Z"
    out = _lock(d)[1]
    assert out["take"] is True and out["stale"] is True and out["abort_run"] is None


def test_ended_holder_still_beating_keeps_the_lock_for_its_post_work():
    out = _lock(_held(holder={"status": "done", "finishedAt": "2026-12-14T09:55:00Z"}))[1]
    assert out["take"] is False


def test_ended_holder_keeps_the_lock_past_one_beat_gap():
    # A run that ended may wait on its reporter and run check for longer than one 15-minute beat gap.
    d = _held(holder={"status": "done", "finishedAt": "2026-12-14T09:40:00Z"})
    d["lock"]["heartbeatAt"] = "2026-12-14T09:40:00Z"
    d["now"] = "2026-12-14T09:58:00Z"
    assert _lock(d)[1]["take"] is False


def test_badly_written_times_count_as_no_beat():
    d = _held(holder={"status": None, "finishedAt": "", "extra": 1}, lane_beats=["14 Dec 2026 10:00 IST", None])
    d["lock"]["heartbeatAt"] = "yesterday"
    d["lock"]["acquiredAt"] = "2026-12-14T08:00:00Z"
    code, out = _lock(d)
    assert code == 0 and out["take"] is True and out["abort_run"] == "r1"
    d["lane_beats"].append("2026-12-14T09:58:00Z")
    assert _lock(d)[1]["take"] is False


def test_lock_without_run_id_is_judged_by_its_times():
    # A lock that names no run may still be a live run's that was written badly, so a recent one is left alone.
    d = _held()
    d["lock"] = {"acquiredAt": "2026-12-14T09:59:00Z"}
    assert _lock(d)[1]["take"] is False
    d["lock"] = {"acquiredAt": "2026-12-14T08:00:00Z"}
    out = _lock(d)[1]
    assert out["take"] is True and out["stale"] is True and out["abort_run"] is None


def test_codex_envelope_is_read_as_the_lock_inside_it():
    # The Codex Site returns {id, data, revision}; passing that whole must not read as a lock that names no run.
    d = _held(holder={"status": "running"})
    d["lock"] = {"id": "run", "revision": "abc", "data": d["lock"]}
    out = _lock(d)[1]
    assert out["take"] is False and "r1 is in progress" in out["reason"]


def test_badly_typed_run_id_and_trigger_do_not_stop_every_run():
    d = _held()
    d["lock"] = {"runId": None, "trigger": 1, "acquiredAt": "2026-12-14T08:00:00Z"}
    code, out = _lock(d)
    assert code == 0 and out["take"] is True


def test_silent_holder_is_stale_and_aborted():
    d = _held(holder={"status": "running"})
    d["lock"]["heartbeatAt"] = "2026-12-14T08:40:00Z"
    d["lock"]["acquiredAt"] = "2026-12-14T08:30:00Z"
    out = _lock(d)[1]
    assert out["take"] is True and out["abort_run"] == "r1" and "not been heard from" in out["reason"]


def test_lane_beats_keep_the_holder_alive():
    d = _held(holder={"status": "running"}, lane_beats=["2026-12-14T09:40:00Z"])
    d["lock"]["heartbeatAt"] = "2026-12-14T09:00:00Z"
    d["lock"]["acquiredAt"] = "2026-12-14T08:50:00Z"
    assert _lock(d)[1]["take"] is False


def test_holder_past_budget_keeps_the_lock_while_beating():
    d = _held(holder={"status": "running"})
    d["lock"]["acquiredAt"] = "2026-12-14T05:00:00Z"
    d["lock"]["heartbeatAt"] = "2026-12-14T09:59:00Z"
    assert _lock(d)[1]["take"] is False


def test_full_panel_docs_and_unbeaten_lanes_are_accepted():
    d = _held(holder={"status": "running", "startedAt": "2026-12-14T09:30:00Z", "trigger": "scheduled", "lanes": [], "check": None},
              lane_beats=[None, "2026-12-14T09:55:00Z"], trigger="catch_up")
    d["lock"]["note"] = "extra field"
    code, out = _lock(d)
    assert code == 0 and out["take"] is False
    out = _lock({"now": NOW, "run_id": "r2", "trigger": "catch_up"})[1]
    assert out["write"]["trigger"] == "catch_up"


def test_holder_without_runs_doc_waits_until_silent():
    assert _lock(_held())[1]["take"] is False
    d = _held()
    d["lock"]["heartbeatAt"] = None
    d["lock"]["acquiredAt"] = "2026-12-14T08:40:00Z"
    out = _lock(d)[1]
    assert out["take"] is True and out["abort_run"] is None


def test_bad_input_is_refused():
    code, out = _lock({"now": NOW})
    assert code == 2 and out["ok"] is False


def test_released_lock_is_free():
    d = _held(holder={"status": "running"})
    d["lock"]["releasedAt"] = "2026-12-14T09:58:00Z"
    out = _lock(d)[1]
    assert out["take"] is True and out["stale"] is False and out["abort_run"] is None and "released" in out["reason"]


def test_aborted_holder_that_still_beats_keeps_the_lock():
    assert _lock(_held(holder={"status": "aborted"}))[1]["take"] is False
    d = _held(holder={"status": "aborted"})
    d["lock"]["heartbeatAt"] = "2026-12-14T08:00:00Z"
    d["lock"]["acquiredAt"] = "2026-12-14T07:50:00Z"
    out = _lock(d)[1]
    assert out["take"] is True and out["abort_run"] is None


def test_future_beat_is_ignored():
    d = _held(holder={"status": "running"})
    d["lock"]["heartbeatAt"] = "2026-12-14T15:30:00Z"
    d["lock"]["acquiredAt"] = "2026-12-14T08:00:00Z"
    assert _lock(d)[1]["take"] is True
    d["lock"]["heartbeatAt"] = "2026-12-14T10:03:00Z"
    assert _lock(d)[1]["take"] is False


def test_future_acquired_time_does_not_keep_a_dead_holder():
    d = _held(holder={"status": "running"})
    d["lock"] = {"runId": "r1", "acquiredAt": "2026-12-14T15:30:00Z"}
    out = _lock(d)[1]
    assert out["take"] is True and out["stale"] is True and out["abort_run"] == "r1"


def test_time_without_offset_is_read_in_the_users_offset():
    # 15:30 written without its offset at UTC+5:30 is 10:00Z: a live lock, not one from the future.
    d = _held(holder={"status": "running"}, local_offset_minutes=330)
    d["lock"] = {"runId": "r1", "acquiredAt": "2026-12-14T15:30:00"}
    assert _lock(d)[1]["take"] is False
    d["lock"]["acquiredAt"] = "2026-12-14T13:00:00"
    assert _lock(d)[1]["take"] is True


def test_time_without_offset_and_no_offset_given_keeps_the_lock():
    # Without the user's offset the time could be fresh in some time zone, so the lock is not handed over on it.
    d = _held(holder={"status": "running"})
    d["lock"] = {"runId": "r1", "acquiredAt": "2026-12-14T15:30:00"}
    assert _lock(d)[1]["take"] is False


def test_codex_envelope_holder_is_read_too():
    d = _held(holder={"id": "r1", "revision": "x", "data": {"status": "done", "finishedAt": "2026-12-14T09:20:00Z"}})
    d["lock"]["heartbeatAt"] = "2026-12-14T09:20:00Z"
    d["lock"]["acquiredAt"] = "2026-12-14T09:00:00Z"
    out = _lock(d)[1]
    assert out["take"] is True and out["abort_run"] is None and "has ended" in out["reason"]


def test_any_404_is_not_a_redeploy():
    out = _lock({"now": NOW, "run_id": "r2", "store_error": "404 Not Found"})[1]
    assert out["take"] is False and out["redeploy"] is False


def test_refused_create_with_no_text_does_not_take_the_lock():
    out = _lock({"now": NOW, "run_id": "r2", "store_error": ""})[1]
    assert out["take"] is False and out["write"] is None


def test_input_that_is_not_an_object_exits_2():
    r = subprocess.run([sys.executable, str(SCRIPT), "lock"], input="[]", capture_output=True, text=True)
    assert r.returncode == 2


def test_lock_without_times_is_stale_not_an_error():
    d = _held()
    d["lock"] = {"runId": "r1"}
    code, out = _lock(d)
    assert code == 0 and out["take"] is True and out["stale"] is True
    d["lock"]["heartbeatAt"] = "2026-12-14T09:55:00Z"
    assert _lock(d)[1]["take"] is False


def test_own_lock_without_acquired_time_gets_one():
    d = {"now": NOW, "run_id": "r1", "lock": {"runId": "r1"}}
    out = _lock(d)[1]
    assert out["mine"] is True and out["write"]["acquiredAt"].startswith("2026-12-14T10:00")


def test_now_without_offset_is_refused():
    code, out = _lock({"now": "2026-12-14T15:30:00", "run_id": "r2"})
    assert code == 2


def test_lock_the_panel_cannot_store_stops_with_redeploy_needed():
    # The create was refused but no lock doc can be read back: the panel does not keep the lock (a Codex Site deployed
    # before the run lock refuses the collection). Running without it could start a second run, so stop.
    code, out = _lock({"now": NOW, "run_id": "r2", "store_error": "404 Unknown collection"})
    assert code == 0 and out["take"] is False and out["redeploy"] is True
    assert "redeploy" in out["reason"] and out["write"] is None


def test_store_error_with_a_readable_lock_is_judged_normally():
    # A refused create next to a lock doc that reads back is the normal "another run holds it" case.
    out = _lock(_held(holder={"status": "running"}, store_error="already exists"))[1]
    assert out["take"] is False and out["redeploy"] is False and "r1 is in progress" in out["reason"]


def test_a_refused_create_and_a_failed_read_back_is_not_called_a_redeploy():
    # Only a refused collection means the panel must be redeployed; any other refusal with no lock read back stops
    # this run quietly, without telling the user to redeploy.
    out = _lock({"now": NOW, "run_id": "r2", "store_error": "409 Record changed"})[1]
    assert out["take"] is False and out["redeploy"] is False and out["write"] is None


def test_free_lock_needs_no_redeploy():
    assert _lock({"now": NOW, "run_id": "r2"})[1]["redeploy"] is False


def test_aborted_holder_closed_by_its_own_check_has_ended():
    # The runner's own last check closed it (check.final or check.unfinished), so it is not still working:
    # after the short grace, Run now is not refused for 75 minutes.
    for check in ({"final": True}, {"unfinished": "recording stopped"}):
        d = _held(holder={"status": "aborted", "check": check})
        d["lock"]["heartbeatAt"] = "2026-12-14T09:20:00Z"
        d["lock"]["acquiredAt"] = "2026-12-14T09:00:00Z"
        out = _lock(d)[1]
        assert out["take"] is True and "has ended (aborted)" in out["reason"]
    d = _held(holder={"status": "aborted", "check": {"final": "yes"}})
    d["lock"]["heartbeatAt"] = "2026-12-14T09:20:00Z"
    d["lock"]["acquiredAt"] = "2026-12-14T09:00:00Z"
    assert _lock(d)[1]["take"] is False
