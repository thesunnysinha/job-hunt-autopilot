"""Record and replay: a verified path through a form, replayed from today's answers with a fallback at the first miss."""
import copy
import json
import subprocess
import sys
from pathlib import Path

ROOT = (Path(__file__).resolve().parents[1] / "plugin")
sys.path.insert(0, str(ROOT / "scripts"))
import jobhunt_recipes as R  # noqa: E402

FORMS = ROOT.parent / "tests" / "fixtures" / "forms"
FIX = json.loads((FORMS / "profile.json").read_text())
WORKDAY = (FORMS / "workday-application-questions.html").read_text()
URL = "https://acme.wd3.myworkdayjobs.com/en-US/careers/job/Bengaluru/AI-Engineer_R123/apply"
WD_STEPS = [
    {"page": 1, "kind": "fill", "label": "First Name", "type": "text", "value": "Asha"},
    {"page": 1, "kind": "fill", "label": "Last Name", "type": "text"},
    {"page": 1, "kind": "fill", "label": "Email Address", "type": "text"},
    {"page": 1, "kind": "fill", "label": "Phone Number", "type": "tel"},
    {"page": 1, "kind": "upload", "label": "Upload Resume", "source": "resume"},
    {"page": 1, "kind": "select", "label": "Are you legally authorized to work in India?", "type": "select"},
    {"page": 1, "kind": "select", "label": "Will you now or in the future require visa sponsorship?", "type": "select"},
    {"page": 1, "kind": "fill", "label": "How many years of total experience do you have?", "type": "text"},
    {"page": 1, "kind": "check", "label": "I have read and agree to the terms and conditions", "type": "checkbox"},
    {"page": 1, "kind": "click", "text": "Save and Continue"},
    {"page": 2, "kind": "fill", "label": "Password", "type": "password"},
    {"page": 2, "kind": "click", "text": "Submit"},
]


def _recipe():
    out = R.record({"url": URL, "verified": True, "applicationId": "app1", "now": "2026-12-13T10:00:00Z", "steps": WD_STEPS})
    assert out["ok"], out
    return out


def test_keys():
    assert R.key(URL) == "acme.wd3.myworkdayjobs.com"
    assert R.key("https://www.naukri.com/job-listings-ai-engineer-123") == "naukri.com"
    assert R.key("https://boards.greenhouse.io/acme/jobs/42") == "boards.greenhouse.io/acme"
    assert R.key("https://jobs.lever.co/globex/abc/apply") == "jobs.lever.co/globex"
    assert R.key("not a url") == ""


def test_record_keeps_no_values_and_drops_users_steps():
    out = _recipe()
    rec = out["recipe"]
    assert rec["key"] == "acme.wd3.myworkdayjobs.com" and rec["pages"] == 2
    assert "Asha" not in json.dumps(rec) and all("value" not in s for s in rec["steps"])
    labels = [s.get("label") for s in rec["steps"]]
    assert "I have read and agree to the terms and conditions" not in labels and "Password" not in labels
    assert len(out["dropped"]) == 2
    assert rec["steps"][-1] == {"page": 2, "kind": "submit", "text": "Submit"}


def test_record_needs_verified_and_submit():
    assert R.record({"url": URL, "verified": False, "steps": WD_STEPS})["ok"] is False
    no_submit = [s for s in WD_STEPS if s.get("text") != "Submit"]
    assert R.record({"url": URL, "verified": True, "steps": no_submit})["reasons"] == ["no submit step: the path is incomplete"]


def test_plan_falls_back_at_first_unanswered_step():
    rec = _recipe()["recipe"]
    out = R.plan({"recipe": rec, "page": 1, "html": WORKDAY, "profile": FIX["profile"], "answers": FIX["answers"]})
    assert out["use"] is True
    kinds = [a["kind"] for a in out["actions"]]
    assert kinds == ["fill", "fill", "fill", "fill", "upload", "select"]
    assert out["actions"][0]["value"] == "Asha"
    assert out["fallback"] == {"step": 6, "reason": "needs answer"}
    assert out["users_steps"] == ["I have read and agree to the terms and conditions"]


def test_plan_replays_whole_page_when_answers_exist():
    rec = _recipe()["recipe"]
    answers = copy.deepcopy(FIX["answers"])
    answers[-1] = {"id": "visa", "question": "Will you now or in the future require visa sponsorship?", "answer": "No"}
    out = R.plan({"recipe": rec, "page": 1, "html": WORKDAY, "profile": FIX["profile"], "answers": answers})
    assert out["fallback"] is None, out["fallback"]
    assert out["actions"][-1] == {"step": 8, "kind": "click", "text": "Save and Continue", "selector": None}
    assert out["unrecorded"] == []


def test_plan_page_two_stops_before_submit_and_live_fields():
    rec = _recipe()["recipe"]
    out = R.plan({"recipe": rec, "page": 2, "fields": [], "buttons": ["Back", "Submit"], "profile": {}, "answers": []})
    assert out["actions"] == [{"step": 0, "kind": "submit", "text": "Submit",
                               "note": "stop here: run the safety gate for submit_application, then submit once"}]


def test_plan_form_changed():
    rec = _recipe()["recipe"]
    fields = [{"label": "First Name", "type": "text", "required": True, "selector": "[data-jha-field=\"0\"]"},
              {"label": "Notice period in days", "type": "text", "required": True}]
    out = R.plan({"recipe": rec, "page": 1, "fields": fields, "buttons": [], "profile": FIX["profile"], "answers": FIX["answers"]})
    assert out["actions"][0]["selector"] == "[data-jha-field=\"0\"]"
    assert out["fallback"]["step"] == 1 and "not on this page" in out["fallback"]["reason"]
    assert out["unrecorded"] == ["Notice period in days"]


def test_disabled_recipe_is_not_used():
    rec = {**_recipe()["recipe"], "userDisabled": True}
    assert R.plan({"recipe": rec, "page": 1, "html": WORKDAY})["use"] is False


def test_result_turns_off_after_two_failures():
    rec = _recipe()["recipe"]
    rec = R.result({"recipe": rec, "ok": True, "now": "t1"})["recipe"]
    assert (rec["uses"], rec["successes"], rec["disabled"]) == (1, 1, False)
    rec = R.result({"recipe": rec, "ok": False, "failed_step": 3, "now": "t2"})["recipe"]
    assert rec["disabled"] is False and rec["consecutiveFailures"] == 1
    rec = R.result({"recipe": rec, "ok": False, "failed_step": 3, "now": "t3"})["recipe"]
    assert rec["disabled"] is True and rec["failures"] == 2 and rec["lastFailure"] == {"step": 3, "at": "t3"}


def test_cli():
    script = str(ROOT / "scripts" / "jobhunt_recipes.py")
    out = subprocess.run([sys.executable, script, "key"], input=json.dumps({"url": URL}), capture_output=True, text=True, check=True)
    assert json.loads(out.stdout) == {"key": "acme.wd3.myworkdayjobs.com"}
    assert subprocess.run([sys.executable, script, "x"], capture_output=True, text=True).returncode == 2


def test_guard_keeps_values_and_user_switch_out_of_recipes():
    import guardlib
    rec = _recipe()["recipe"]
    ok = {"path": f"recipes/{rec['id']}", "data": rec}
    assert guardlib.check_tool("mcp__claude-artifacts__db_write", ok) is None
    bad = {"path": f"recipes/{rec['id']}", "data": {**rec, "steps": [{"kind": "fill", "label": "Email", "value": "a@example.com"}]}}
    assert "never a value" in guardlib.check_tool("mcp__claude-artifacts__db_write", bad)
    as_text = {"path": f"recipes/{rec['id']}", "data": json.dumps({"steps": [{"password": "x"}]})}
    assert guardlib.check_tool("mcp__claude-artifacts__db_write", as_text)
    switch = {"docs": [{"path": f"recipes/{rec['id']}", "data": {"userDisabled": False}}]}
    assert "only the user" in guardlib.check_tool("mcp__claude-artifacts__db_write", switch)
