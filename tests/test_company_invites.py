"""Company invites (Cutshort "invited by companies" and the like) are read first, still pass every gate, and never
replace the platform's normal search."""
import json
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parent.parent / "plugin"
sys.path.insert(0, str(ROOT / "scripts"))

from jobhunt.workflow import InviteInput, invites  # noqa: E402

HOSTS = ["cutshort.io"]


def _inv(**kw):
    base = {"company": "Acme", "role": "AI Engineer", "url": "https://cutshort.io/job/ai-engineer-acme-1"}
    base.update(kw)
    return base


def _run(cards, **kw):
    return invites(InviteInput(platform="Cutshort", platform_hosts=kw.pop("hosts", HOSTS), invites=cards, **kw))


def test_pending_invites_become_jobs_in_the_page_order():
    out = _run([_inv(company="B", url="https://cutshort.io/job/b"), _inv(company="A", url="https://cutshort.io/job/a")])
    assert [j["company"] for j in out.jobs] == ["B", "A"]
    assert all(j["source"] == "invite" and j["origin"] == "invite" and j["platform"] == "Cutshort" for j in out.jobs)
    assert out.jobs[0]["link"] == "https://cutshort.io/job/b" and out.skipped == []


def test_apply_mode_words_map_to_the_fit_gate_values():
    words = {"One-click": "one_click", "1 click apply": "one_click", "Easy Apply": "easy", "quick_apply": "quick",
             "Quick": "quick", "Apply": None, "I’m interested!": None, "Easy Apply ›": "easy", "Apply on company site": "external",
             "Apply on company website": "external", "something else": None, "": None}
    out = _run([_inv(company=f"Co{n}", url=f"https://cutshort.io/m{n}", applyMode=w) for n, w in enumerate(words)])
    assert [j["apply_mode"] for j in out.jobs] == list(words.values())
    assert [j["leaves_platform"] for j in out.jobs] == [v == "external" for v in words.values()]
    assert all("apply_url" not in j for j in out.jobs)  # the card's link is the board's own page


def test_off_platform_links_leave_the_board_and_unsafe_links_are_skipped():
    out = _run([
        _inv(company="A", url="https://cutshort.io:x@example.com/a"),
        _inv(company="B", url="https://evil.com\\.cutshort.io/a"),
        _inv(company="C", url="https://cutshort.io.evil.com/a"),
        _inv(company="D", url="https://app.cutshort.io/a", applyMode="one_click"),
        _inv(company="E", url="https://www.cutshort.io/e"),
        _inv(company="F", url="https://acme-careers.example/apply"),
    ])
    by = {j["company"]: j for j in out.jobs}
    assert sorted(by) == ["C", "D", "E", "F"]
    assert [by[c]["leaves_platform"] for c in "CDEF"] == [True, False, False, True]
    assert by["F"]["apply_mode"] == "external" and by["F"]["apply_url"] == "https://acme-careers.example/apply"
    assert by["D"]["apply_mode"] == "one_click" and "apply_url" not in by["D"]
    assert [s["why"] for s in out.skipped] == ["the invite link could not be read safely"] * 2


def test_hosts_come_from_search_templates_and_only_the_named_hosts_count():
    hosts = ["https://www.naukri.com/{keywords}-jobs-in-{location}", "https://{location}.indeed.com/jobs", None, 7]
    out = _run([_inv(company="A", url="https://www.naukri.com/job/1", applyMode="Easy Apply"),
                _inv(company="B", url="https://in.indeed.com/viewjob?jk=1")], hosts=hosts)
    by = {j["company"]: j for j in out.jobs}
    assert by["A"]["leaves_platform"] is False and by["A"]["apply_mode"] == "easy"
    assert by["B"]["leaves_platform"] is True  # a template host is not guessed: the link check decides
    out = _run([_inv(url="https://evil.github.io/x")], hosts=["https://foo.github.io/jobs"])
    assert out.jobs[0]["leaves_platform"] is True and out.jobs[0]["apply_url"] == "https://evil.github.io/x"


def test_bad_applied_and_duplicate_cards_are_skipped_with_a_reason():
    out = _run([
        _inv(url="http://cutshort.io/job/plain"),
        _inv(company="Done Co", role="GenAI Engineer", url="https://cutshort.io/job/done"),
        _inv(url="https://cutshort.io/job/keep"),
        _inv(company=" acme ", role="AI  engineer", url="https://cutshort.io/job/other-link"),
        _inv(role="", url="https://cutshort.io/job/norole"),
        "not a card",
        {"link": "https://cutshort.io/j9", "company": ["x"]},
    ], applied_keys=["Done  Co|GenAI Engineer"])
    assert [j["link"] for j in out.jobs] == ["https://cutshort.io/job/keep"]
    assert [s["why"] for s in out.skipped] == ["not an https link", "already applied", "listed twice",
                                               "the invite card shows no company or role",
                                               "the invite card could not be read; check it on the site",
                                               "the invite card could not be read; check it on the site"]
    assert out.skipped[-1]["url"] == "https://cutshort.io/j9"


def test_key_names_nulls_and_extra_card_fields_are_tolerated():
    out = _run([{"company": "Co", "title": "ML Engineer", "link": "https://cutshort.io/j", "apply_mode": None,
                 "state": "open", "deadline": "2026-12-20"}], applied_keys=None)
    assert out.jobs[0]["role"] == "ML Engineer" and out.jobs[0]["apply_mode"] is None


def test_turned_off_reads_nothing_and_unset_means_on():
    out = _run([_inv()], enabled=False)
    assert out.jobs == [] and "off" in out.reasons[0]
    assert len(_run([_inv()], enabled=None).jobs) == 1


def test_an_empty_key_does_not_hide_its_other_spelling():
    out = _run([{"company": "A", "role": None, "title": "ML", "url": "", "link": "https://cutshort.io/j"}])
    assert out.jobs[0]["role"] == "ML" and out.jobs[0]["link"] == "https://cutshort.io/j"


def test_hosts_given_as_links_or_with_www_still_match_and_are_required():
    for hosts in (["https://cutshort.io"], ["www.cutshort.io"], ["  ", "cutshort.io"]):
        assert _run([_inv()], hosts=hosts).jobs[0]["leaves_platform"] is False, hosts
    for bad in ([], ["  "], [None]):
        with pytest.raises(ValidationError):
            _run([_inv()], hosts=bad)
    with pytest.raises(ValidationError):
        InviteInput(platform="Cutshort", platform_hosts=HOSTS, invites=[], typo=1)


def test_cli_invites():
    data = {"platform": "Cutshort", "platform_hosts": HOSTS, "invites": [_inv()]}
    r = subprocess.run([sys.executable, str(ROOT / "scripts/jobhunt_workflow.py"), "invites"], input=json.dumps(data),
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert json.loads(r.stdout)["jobs"][0]["source"] == "invite"


def test_invites_wired_through_lane_and_gates_and_search_still_runs():
    read = lambda p: (ROOT / p).read_text()
    rp = read("skills/run-platforms/SKILL.md")
    sec = rp[rp.index("### Company invites"):rp.index("### Search")]
    for n in ("invitesUrl", "jobhunt_workflow.py invites", "fit-triager", "`fit` gate", "answer-preparer", "`answer` gate",
              "`safety` gate", "applyToInvites", "Never decline", "login wall", "Never type a password", "leaves_platform",
              "link-validator", "quickApplyOnly", "pending list", "never replace it", "{company, role, url, applyMode}"):
        assert n in sec, n
    runner = read("agents/platform-runner.md")
    assert runner.index("then company invites") < runner.index("then discover")
    assert "not on the Company site lane" in runner
    for n in ('`invitesUrl: "none"`', "pass `quick`"):
        assert n in sec, n
    ft = read("agents/fit-triager.md")
    assert "ahead of other kept jobs" in ft and "not a company invite" in ft
    for p in ("skills/run-pipeline/SKILL.md", "agents/reporter.md", "skills/setup-dashboard/SKILL.md"):
        assert "`invite`" in read(p), p
    assert "Cutshort invites" in read("skills/apply-job-boards/references/data-first.md")
    assert '["applyToInvites"' in read("skills/setup-dashboard/references/dashboard.html")
    assert "`applyToInvites`" in read("docs/SETTINGS.md")
    assert "company_invites" in read("scripts/jobhunt_migrate.py")
    assert "then discover" in read("skills/setup-schedule/references/scheduled-prompt.md")


def test_an_unreleased_migration_counts_as_the_current_version():
    import importlib.util
    spec = importlib.util.spec_from_file_location("mig", ROOT / "scripts/jobhunt_migrate.py")
    mig = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mig)
    cur = mig.current_version()
    # a release names its migrations; one added since stays "unreleased" until then and counts as the current version
    mig.MIGRATIONS = [*mig.MIGRATIONS, ("unreleased", "sample_step", "A sample change", "", False, "")]
    steps = {s["id"]: s for s in mig.plan("0.42.0", set())["steps"]}
    assert steps["sample_step"]["since"] == cur
    assert steps["company_invites"]["since"] == "0.43.0"
    assert "sample_step" not in {s["id"] for s in mig.plan(cur, set())["steps"]}


def test_a_panel_republish_is_not_planned_again_once_its_version_is_reached():
    import importlib.util
    spec = importlib.util.spec_from_file_location("mig", ROOT / "scripts/jobhunt_migrate.py")
    mig = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mig)
    cur = mig.current_version()
    have = {c for *_, c, _a, _q in mig.MIGRATIONS if c and c != "dashboard"}
    assert mig.plan(cur, have)["steps"] == []
    ids = [s["id"] for s in mig.plan("0.43.0", have)["steps"]]
    assert ids[:2] == ["settings_section", "sidebar_groups"]
    vers = [mig.vt(v) for v, *_ in mig.MIGRATIONS if v.startswith("0.4")]
    assert vers == sorted(vers), "0.4x migrations are listed oldest first, so upgrades run them in order"
