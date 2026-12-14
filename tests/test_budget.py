import json
import subprocess
import sys
from pathlib import Path

from jobhunt.workflow import BudgetInput, budget

SCRIPT = (Path(__file__).resolve().parents[1] / "plugin") / "scripts" / "jobhunt_workflow.py"
RUN = "2026-12-13T10:00:00Z"


def b(now, **kw):
    return budget(BudgetInput(now=now, run_started_at=RUN, **kw))


def test_no_limits_never_stops():
    d = budget(BudgetInput(now="2026-12-13T20:00:00Z", job_started_at=RUN, job_minutes=0, max_actions=0))
    assert d.start_next_job and not d.stop_job and d.run_minutes_left is None


def test_job_over_its_minutes_is_stopped_before_submit():
    d = b("2026-12-13T10:20:00Z", job_started_at="2026-12-13T10:04:00Z", job_minutes=15, stage="apply")
    assert d.stop_job and not d.start_next_job
    assert d.job_minutes_left == -1.0
    assert "used its 15 minutes at the apply stage" in d.reasons[0]


def test_job_is_never_stopped_after_submit_or_at_verify():
    late = dict(job_started_at="2026-12-13T10:00:00Z", job_minutes=15)
    assert not b("2026-12-13T10:40:00Z", submitted=True, stage="apply", **late).stop_job
    d = b("2026-12-13T10:40:00Z", stage="verify", **late)
    assert not d.stop_job and "already submitted" in d.reasons[0]


def test_action_cap():
    d = b("2026-12-13T10:05:00Z", job_started_at="2026-12-13T10:04:00Z", actions=150, max_actions=150, stage="prepare")
    assert d.stop_job and "150 browser actions" in d.reasons[0]


def test_run_budget_decides_whether_another_job_fits():
    assert b("2026-12-13T10:30:00Z", run_minutes=60).start_next_job
    tight = b("2026-12-13T10:50:00Z", run_minutes=60, typical_job_minutes=8)
    assert not tight.start_next_job and tight.run_minutes_left == 10.0
    assert b("2026-12-13T10:50:00Z", run_minutes=60, typical_job_minutes=4).start_next_job


def test_run_running_out_stops_a_job_before_submit_only():
    mid = dict(run_minutes=60, job_started_at="2026-12-13T10:52:00Z", stage="apply")
    assert b("2026-12-13T10:56:00Z", **mid).stop_job
    assert not b("2026-12-13T10:56:00Z", submitted=True, **mid).stop_job


def test_cli_budget():
    r = subprocess.run([sys.executable, str(SCRIPT), "budget"], capture_output=True, text=True,
                       input=json.dumps({"now": "2026-12-13T10:20:00Z", "job_started_at": RUN, "stage": "apply"}))
    assert r.returncode == 0 and json.loads(r.stdout)["stop_job"] is True
    bad = subprocess.run([sys.executable, str(SCRIPT), "budget"], capture_output=True, text=True, input=json.dumps({"now": "x"}))
    assert bad.returncode == 2
