"""The control panel design is plugin content: guard its structure and that its script parses."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

DASH = (Path(__file__).resolve().parents[1] / "plugin") / "skills" / "setup-dashboard" / "references" / "dashboard.html"
HTML = DASH.read_text()
SECTIONS = ["overview", "attention", "schedule", "queue", "inbox", "memory", "applications", "documents", "platforms", "answers", "profile"]


def test_sections_present():
    for s in SECTIONS:
        assert f'["{s}",' in HTML, s


def test_self_contained_and_themed():
    assert not re.search(r"<script[^>]+src=|<link[^>]+href=\"http|@import", HTML)
    assert "prefers-color-scheme" in HTML and 'data-theme="dark"' in HTML
    assert "—" not in HTML


def test_no_innerhtml_on_data():
    # data from the database must reach the DOM through textContent only
    uses = re.findall(r"innerHTML", HTML)
    assert len(uses) == 1  # the static icon table only


def test_urls_are_https_gated():
    assert "safeUrl" in HTML and "https:" in HTML


def test_profile_save_preserves_unknown_keys():
    assert "ref.update(d)" in HTML and "Other saved facts" in HTML


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_script_parses(tmp_path):
    js = re.search(r"<script>(.*)</script>", HTML, re.S).group(1)
    f = tmp_path / "d.js"
    f.write_text(js)
    r = subprocess.run(["node", "--check", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_queue_is_https_only_and_documented_for_runs():
    assert 'collection("queue")' in HTML or 'save("queue"' in HTML
    assert 'safeUrl(url)' in HTML
    root = DASH.parent.parent.parent
    for skill in ("run-pipeline", "run-platforms"):
        text = (root / skill / "SKILL.md").read_text()
        assert "Queue first" in text and "user_queued" in text


def test_schedule_inbox_memory_wiring():
    for need in ('"Claude Code Remote"', 'fire_trigger', 'update_trigger', 'listen(db,"runs"', 'listen(db,"inbox"', 'listen(db,"handoffs"', 'listen(db,"memory"', "Approve to send"):
        assert need in HTML, need
    # the panel must never write 'sent' itself: only Claude sends
    assert 'draftStatus:"sent"' not in HTML


def test_hooks_and_new_skills_exist():
    root = DASH.parent.parent.parent
    for skill in ("check-inbox", "handoff-to-user", "hunt-memory"):
        assert (root / skill / "SKILL.md").is_file(), skill
    hooks = (root.parent / "hooks" / "hooks.json").read_text()
    assert "PreToolUse" in hooks and "guard.py" in hooks


def test_sync_accounts_and_palette_wired():
    html = ((Path(__file__).resolve().parents[1] / "plugin") / "skills/setup-dashboard/references/dashboard.html").read_text()
    for needle in ("syncView", "accountsView", 'listen(db,"accounts"', "syncTodo", 'id="cmd"', "toggleTheme"):
        assert needle in html, needle
    assert ((Path(__file__).resolve().parents[1] / "plugin") / "skills/sync-platforms/SKILL.md").is_file()
    assert ((Path(__file__).resolve().parents[1] / "plugin") / "agents/account-creator.md").is_file()


def test_setup_ends_with_schedule():
    root = (Path(__file__).resolve().parents[1] / "plugin")
    assert "setup-schedule" in (root / "skills/setup-job-profile/SKILL.md").read_text()
    assert "setup-schedule" in (root / "skills/start-job-hunt/SKILL.md").read_text()
    body = (root / "skills/setup-schedule/SKILL.md").read_text().lower().replace("endsat", "endsAt")
    for needle in ("askuserquestion", "list scheduled tasks again", "endsAt", "requires_local_device"):
        assert needle in body, needle


def test_gmail_handler_is_single_mail_owner():
    root = (Path(__file__).resolve().parents[1] / "plugin")
    agent = (root / "agents/gmail-handler.md").read_text()
    for needle in ("`reply` gate", "lint", "Only the user sets `approved`", "Never forward"):
        assert needle in agent, needle
    assert "gmail-handler" in (root / "skills/run-pipeline/SKILL.md").read_text()
    assert "gmail-handler" in (root / "agents/account-creator.md").read_text()


def test_blocked_reply_and_screenshot_wired():
    root = (Path(__file__).resolve().parents[1] / "plugin")
    html = (root / "skills/setup-dashboard/references/dashboard.html").read_text()
    for needle in ("replyBox", "shotImg", "lightbox", "userAction", "Open the page where it is blocked", 'collection("shots")'):
        assert needle in html, needle
    assert "shotprep.py" in (root / "skills/report-blocker/SKILL.md").read_text()


def test_parallel_lane_rules_documented():
    root = (Path(__file__).resolve().parents[1] / "plugin")
    agent = (root / "agents/platform-runner.md").read_text()
    for needle in ("own tab", "tabId", "claims/", "no `ifVersion`", "Do not write `runs`", "never type a password"):
        assert needle in agent, needle
    pipe = (root / "skills/run-pipeline/SKILL.md").read_text()
    assert "platform-runner" in pipe and "run_in_background: true" in pipe and "parallelPlatforms" in pipe


def test_explore_settings_wired():
    root = (Path(__file__).resolve().parents[1] / "plugin")
    html = (root / "skills/setup-dashboard/references/dashboard.html").read_text()
    for k in ("keepExploring", "exploreGoogleJobs", "runBudgetMinutes", "explorePercent"):
        assert k in html, k
    agent = (root / "agents/explorer.md").read_text()
    assert "Never click Apply" in agent and "link" in agent and "disabled" in (root / "skills/explore-sources/SKILL.md").read_text() or "enabled: false" in (root / "skills/explore-sources/SKILL.md").read_text()
    assert "explorer" in (root / "skills/run-pipeline/SKILL.md").read_text()


def test_mail_opportunity_team_flow():
    root = (Path(__file__).resolve().parents[1] / "plugin")
    chk = (root / "skills/check-inbox/SKILL.md").read_text()
    for n in ("opportunity", "leads/{id}", "attachResume", "Never write `queue`", "Never share a file or change its Drive permissions"):
        assert n in chk, n
    assert "leads" in (root / "skills/run-pipeline/SKILL.md").read_text() and "link-validator" in (root / "skills/run-pipeline/SKILL.md").read_text()
    html = (root / "skills/setup-dashboard/references/dashboard.html").read_text()
    for n in ("Found in your email", 'listen(db,"leads","leads")', "applyLinks", "opportunity:"):
        assert n in html, n
    assert "never opens an apply link" in (root / "agents/gmail-handler.md").read_text() or "never open an apply link" in (root / "agents/gmail-handler.md").read_text()


def test_platform_syncer_runs_every_run():
    root = (Path(__file__).resolve().parents[1] / "plugin")
    agent = (root / "agents/platform-syncer.md").read_text()
    for n in ("every run", "own browser tab", "sync` gate", "not_checked", "autoFixProfiles"):
        assert n in agent, n
    pipe = (root / "skills/run-pipeline/SKILL.md").read_text()
    assert "`platform-syncer` agent, on every run" in pipe and "syncRan" in pipe and "once a day" not in pipe.split("## Every run")[1].split("## Parallel")[0].replace('never "once a day"', "")
    assert "once a day" not in (root / "skills/sync-platforms/SKILL.md").read_text()


def test_schedule_prompt_single_source_and_refresh():
    root = (Path(__file__).resolve().parents[1] / "plugin")
    prompt = (root / "skills/setup-schedule/references/scheduled-prompt.md").read_text()
    for n in ("platform-syncer", "gmail-handler", "mail leads", "parallelPlatforms", "keepExploring", "endsAt", "Never type passwords"):
        assert n in prompt, n
    sk = (root / "skills/setup-schedule/SKILL.md").read_text()
    assert "scheduled-prompt.md" in sk and "update_trigger" in sk and "is not in the list" in sk
    assert "Read the dashboard slug" not in sk
    assert "3b" in (root / "skills/upgrade-plugin/SKILL.md").read_text()


def test_run_records_parallel_mode():
    root = (Path(__file__).resolve().parents[1] / "plugin")
    pipe = (root / "skills/run-pipeline/SKILL.md").read_text()
    for n in ("fallbackReason", "`mode`", "Never fall back silently"):
        assert n in pipe, n
    assert "startedAt, finishedAt, seconds" in (root / "agents/platform-runner.md").read_text()


def test_crawler_wired():
    root = (Path(__file__).resolve().parents[1] / "plugin")
    agent = (root / "agents/job-crawler.md").read_text()
    for n in ("jobhunt_crawl.py plan", "jobhunt_crawl.py dedupe", "Never click Apply", "link-validator", "WebSearch"):
        assert n in agent, n
    sk = (root / "skills/crawl-jobs/SKILL.md").read_text()
    for n in ("crawl/main", "\"review\"", "Never write the user's `queue`", "quickApplyOnly"):
        assert n in sk, n
    html = (root / "skills/setup-dashboard/references/dashboard.html").read_text()
    for n in ("exploreWebCrawler", "crawlQueriesPerRun", "for you to apply"):
        assert n in html, n


def test_company_site_hunt_wired():
    root = (Path(__file__).resolve().parents[1] / "plugin")
    pipe = (root / "skills/run-pipeline/SKILL.md").read_text()
    for n in ("## Company-site hunt (every run)", "company_site_hunt", "companySiteHunt", "`Company site` lane", "account-creator", "sheet-tracker", "companySites:"):
        assert n in pipe, n
    html = (root / "skills/setup-dashboard/references/dashboard.html").read_text()
    assert '["companySiteHunt","Every run: search the web and apply on company career sites","bool",true]' in html
    assert "P[k]==null&&def===true" in html
    boards = (root / "skills/apply-job-boards/SKILL.md").read_text()
    for n in ("## Company career sites and ATS", "needs: \"signup\"", "approved_version", "posting closed"):
        assert n in boards, n
    assert "Company site lane" in (root / "agents/platform-runner.md").read_text()
    assert "every run" in (root / "skills/crawl-jobs/SKILL.md").read_text()
    prompt = (root / "skills/setup-schedule/references/scheduled-prompt.md").read_text()
    assert "company-site hunt on every run" in prompt and "companySiteHunt" in prompt
    assert "Company sites (every run)" in (root / "skills/run-platforms/SKILL.md").read_text()


def test_five_extras_wired():
    root = (Path(__file__).resolve().parents[1] / "plugin")
    read = lambda p: (root / p).read_text()
    html = read("skills/setup-dashboard/references/dashboard.html")
    for n in ('["answerRecruiterQuestions"', '["useChromeWhenSignedOut"', '["catchUpMissedRuns"', '["noticeOptionRule"',
              "application_confirmation", "needsYou", "Waiting for your answer"):
        assert n in html, n
    # the select's first option is written on save, so it must be the neutral "unset"
    assert '"unset","longer","shorter","nearest","ask"' in html
    # recruiter questions
    rq = read("skills/answer-recruiter-questions/SKILL.md")
    for n in ("Cutshort", "Naukri", "answer-preparer", "submit_application", "record-answers", "answerRecruiterQuestions"):
        assert n in rq, n
    assert "answer-recruiter-questions" in read("agents/platform-runner.md")
    # reply sorting
    inbox = read("skills/check-inbox/SKILL.md")
    for n in ("application_confirmation", "job_alert", "needsYou", "Real replies first"):
        assert n in inbox, n
    assert "real_replies" in read("agents/gmail-handler.md")
    assert "real recruiter replies" in read("agents/reporter.md")
    # Chrome when signed out
    fb = read("skills/browser-fallback/SKILL.md")
    for n in ("## Signed out in the run's browser", "useChromeWhenSignedOut", "tabs_create_mcp", "never solve a CAPTCHA"):
        assert n in fb, n
    for p in ("agents/platform-runner.md", "agents/platform-syncer.md", "skills/run-platforms/SKILL.md", "skills/run-pipeline/SKILL.md"):
        assert "Signed out in the run's browser" in read(p), p
    # catch-up
    sched = read("skills/setup-schedule/SKILL.md")
    for n in ("## 3c. Catch-up check", "catchup-prompt.md", "catchUpTriggerId", "catchUpMissedRuns"):
        assert n in sched, n
    assert "jobhunt_workflow.py catchup" in read("skills/setup-schedule/references/catchup-prompt.md")
    assert "catch-up check" in read("skills/stop-job-hunt/SKILL.md")
    assert "aborted" in read("skills/run-pipeline/SKILL.md")
    # answer gaps
    ra = read("skills/record-answers/SKILL.md")
    for n in ("pending: true", "pending: false", "noticeOptionRule", "Never write an answer the user did not give"):
        assert n in ra, n
    assert "record-answers" in read("agents/answer-preparer.md")
    assert "notice_rule" in read("skills/job-gates/SKILL.md")


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_insights_view_renders_with_sample_and_empty_data(tmp_path):
    js = re.search(r"<script>(.*)</script>", HTML, re.S).group(1)
    pick = lambda name: re.search(rf"^function {name}\(.*?(?=^function |\Z)", js, re.S | re.M).group(0)
    sample = re.search(r"S\.insights=\{as_of[^\n]*", js).group(0)
    harness = """
const text=n=>n.nodeType===3?n.data:(n.kids||[]).map(text).join(" ");
global.document={createElement:t=>({nodeType:1,tag:t,querySelectorAll:()=>[],kids:[],attrs:{},set className(v){this.attrs.class=v},
  addEventListener(){},setAttribute(k,v){this.attrs[k]=v},append(c){this.kids.push(c)}}),
  createTextNode:s=>({nodeType:3,data:s})};
const S={insights:{}};
""" + "\n".join(pick(n) for n in ("h", "kpi", "pct", "insightTable", "insightsView")) + """
let out=insightsView().map(text).join(" ");
if(!out.includes("No insights yet"))throw new Error("empty state missing");
""" + sample + """
out=insightsView().map(text).join(" ");
for(const need of ["Per-site scorecard","LinkedIn","78%","~14","signup (2)","Replies by fit score","fit 5","60%","(few)"])
  if(!out.includes(need))throw new Error("missing "+need);
console.log("ok");
"""
    f = tmp_path / "v.js"
    f.write_text(harness)
    r = subprocess.run(["node", str(f)], capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.strip() == "ok", r.stderr


def test_insights_section_wired():
    assert '["insights","Insights"]' in HTML and 'listen(db,"insights","insights",true)' in HTML


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_referrals_view_renders_with_sample_and_empty_data(tmp_path):
    js = re.search(r"<script>(.*)</script>", HTML, re.S).group(1)
    pick = lambda name: re.search(rf"^function {name}\(.*?(?=^function |\Z)", js, re.S | re.M).group(0)
    consts = "\n".join(re.search(rf"^const {n}=[^\n]*", js, re.M).group(0) for n in ("REF_OPEN", "CHANNELS", "KIND_LABEL"))
    sample = re.search(r"S\.referrals=\[[^\n]*?S\.asks=\[[^\n]*?S\.contacts=\[[^\n]*?\];", js).group(0)
    harness = """
const text=n=>n==null?"":n.nodeType===3?n.data:(n.kids||[]).map(text).join(" ");
global.document={createElement:t=>({nodeType:1,tag:t,querySelectorAll:()=>[],kids:[],attrs:{},set className(v){this.attrs.class=v},
  addEventListener(){},setAttribute(k,v){this.attrs[k]=v},append(c){this.kids.push(c)}}),
  createTextNode:s=>({nodeType:3,data:s})};
const S={referrals:[],asks:[],contacts:[],sels:{},profile:{}};
const chip=s=>({nodeType:3,data:"["+s+"]"}),link=(u,t)=>({nodeType:3,data:t}),fmt=t=>String(t).slice(0,10);
const safeUrl=u=>/^https:\\/\\//.test(u||"")?u:null,save=()=>Promise.resolve(true),del=()=>{},toast=()=>{},render=()=>{},uid=p=>p+"1",confirmDel=()=>true;
""" + consts + "\n" + "\n".join(pick(n) for n in ("h", "refAsks", "daysLeft", "sentLine", "pickRow", "markActed", "keepTyping", "split", "referralsView", "refBody")) + """
const all=()=>referralsView().map(text).join(" ");
let out=all();
for(const need of ["People who can refer you","No contacts yet","No referrals yet","up to 10","Every 24 hours","at most 3"])
  if(!out.includes(need))throw new Error("empty: missing "+need);
""" + sample + """
S.sels={referrals:{key:"r2",at:0,open:true}};out=all();
for(const need of ["Sample Contact","Acme","[asking]","[wanted]","[proposed]","2 to check","1 of 1 asked","Approve all 2 drafts","connection request","not connected yet","send it yourself on whatsapp","They referred me","Skip this job"])
  if(!out.includes(need))throw new Error("sample: missing "+need);
S.profile.referralMode="off";if(!all().includes("Referrals are off"))throw new Error("off note missing");
console.log("ok");
"""
    f = tmp_path / "r.js"
    f.write_text(harness)
    r = subprocess.run(["node", str(f)], capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.strip() == "ok", r.stderr + r.stdout


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_approving_a_referral_draft_keeps_the_approved_text(tmp_path):
    """Sends use approvedBody, which only the panel writes, so approving must store the exact text."""
    js = re.search(r"<script>(.*)</script>", HTML, re.S).group(1)
    pick = lambda name: re.search(rf"^function {name}\(.*?(?=^function |\Z)", js, re.S | re.M).group(0)
    consts = "\n".join(re.search(rf"^const {n}=[^\n]*", js, re.M).group(0) for n in ("REF_OPEN", "CHANNELS", "KIND_LABEL"))
    sample = re.search(r"S\.referrals=\[[^\n]*?S\.asks=\[[^\n]*?S\.contacts=\[[^\n]*?\];", js).group(0)
    harness = """
const text=n=>n==null?"":n.nodeType===3?n.data:(n.kids||[]).map(text).join(" ");
const all=n=>n&&n.nodeType===1?[n,...n.kids.flatMap(all)]:[];
global.document={createElement:t=>({nodeType:1,tag:t,querySelectorAll:()=>[],kids:[],attrs:{},on:{},value:"",set className(v){this.attrs.class=v},
  addEventListener(k,f){this.on[k]=f},setAttribute(k,v){this.attrs[k]=v},append(c){this.kids.push(c);if(this.tag==="textarea"&&c.nodeType===3)this.value+=c.data}}),
  createTextNode:s=>({nodeType:3,data:s})};
const S={referrals:[],asks:[],contacts:[],sels:{},profile:{}},saves=[];
const chip=s=>({nodeType:3,data:"["+s+"]"}),link=(u,t)=>({nodeType:3,data:t}),fmt=t=>String(t).slice(0,10);
const safeUrl=u=>/^https:\\/\\//.test(u||"")?u:null;let save=(c,id,d)=>{saves.push([c,id,d]);return Promise.resolve(true)};
const toasts=[],del=()=>{},toast=m=>toasts.push(m),render=()=>{},uid=p=>p+"1",confirmDel=()=>true;
""" + consts + "\n" + "\n".join(pick(n) for n in ("h", "refAsks", "daysLeft", "sentLine", "pickRow", "markActed", "keepTyping", "split", "referralsView", "refBody")) + """
""" + sample + """
S.sels={referrals:{key:"r2",at:0,open:true}};
const nodes=()=>referralsView().flatMap(all),btn=l=>nodes().filter(n=>n.tag==="button"&&text(n).trim()===l);
(async()=>{
let ns=nodes();ns.find(n=>n.tag==="textarea"&&/Third Contact/.test(n.attrs["aria-label"])).value=" Typed, not saved ";
ns.find(n=>n.tag==="button"&&text(n).trim()==="Approve all 2 drafts").on.click();await new Promise(r=>setTimeout(r,0));
const byId=Object.fromEntries(saves.map(([c,id,d])=>[id,d])),c2=S.asks.find(a=>a.id==="r2--c2");
if(byId["r2--c2"].approvedBody!==c2.draft||byId["r2--c2"].draftStatus!=="approved")throw new Error("approve all: "+JSON.stringify(byId));
if(byId["r2--c3"].approvedBody!=="Typed, not saved"||byId["r2--c3"].draft!=="Typed, not saved"||byId["r2--c3"].draftNote!=="")throw new Error("approve all uses the shown text: "+JSON.stringify(byId));
if(toasts.pop()!=="Approved 2 messages")throw new Error("toast");
S.asks.push({...S.asks.find(a=>a.id==="r2--c2"),id:"r2--c8",name:"Empty Contact",draft:""});
if(!nodes().some(n=>n.tag==="textarea"&&/Empty Contact/.test(n.attrs["aria-label"])))throw new Error("empty proposed draft has no box");
S.asks.pop();const real=save;save=()=>Promise.resolve(false);
nodes().find(n=>n.tag==="button"&&text(n).trim()==="Approve all 2 drafts").on.click();await new Promise(r=>setTimeout(r,0));
if(!/^Approved 0 of 2/.test(toasts.pop()))throw new Error("failed saves reported as approved");save=real;
S.asks.push({...c2,id:"r2--c9",name:"Note Contact",draftNote:"Approve it again, please."});
if(!referralsView().map(text).join(" ").includes("Approve it again, please."))throw new Error("draftNote not shown");
S.asks.pop();Object.assign(c2,{draftStatus:"approved",approvedBody:"Kept text"});
if(!nodes().some(n=>n.tag==="textarea"&&n.value==="Kept text"))throw new Error("approved ask shows approvedBody");
Object.assign(c2,{draftStatus:"proposed"});delete c2.approvedBody;
saves.length=0;ns=nodes();const ta=ns.find(n=>n.tag==="textarea"&&/Another Contact/.test(n.attrs["aria-label"]));
ta.value="  Edited note  ";
const b=ns.find(n=>n.tag==="button"&&text(n).trim()==="Approve to send");b.on.click();
if(JSON.stringify(saves[0])!==JSON.stringify(["referral_asks","r2--c2",{draft:"Edited note",approvedBody:"Edited note",draftNote:"",draftStatus:"approved",approvedAt:saves[0][2].approvedAt}]))throw new Error("approve one: "+JSON.stringify(saves));
saves.length=0;ta.value="   ";b.on.click();if(saves.length)throw new Error("empty text was approved");
console.log("ok")})().catch(e=>{console.error(e.message);process.exit(1)});
"""
    f = tmp_path / "a.js"
    f.write_text(harness)
    r = subprocess.run(["node", str(f)], capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.strip() == "ok", r.stderr + r.stdout


def test_referrals_section_wired():
    for n in ('["referrals","Referrals"]', 'listen(db,"referrals","referrals")', 'listen(db,"contacts","contacts")',
              "referrals:referralsView", '"referralMode"', '"referralWaveSize"', '"referralFollowUpHours"', '"referralMaxFollowUps"',
              'listen(db,"referral_asks","asks")', '"linkedinConnectsPerDay"',
              '"referralMaxPostingAgeDays"', "refTodo()", "userAction:ua"):
        assert n in HTML, n


def test_run_checker_wired():
    root = (Path(__file__).resolve().parents[1] / "plugin")
    agent = (root / "agents/run-checker.md").read_text()
    for n in ("jobhunt_runcheck.py check", "get_permissions" if False else "get_file_permissions", "needs_attention", "Never change sharing"):
        assert n in agent, n
    assert "run-checker" in (root / "skills/run-pipeline/SKILL.md").read_text()
    assert "run-checker" in (root / "skills/setup-schedule/references/scheduled-prompt.md").read_text()
    html = (root / "skills/setup-dashboard/references/dashboard.html").read_text()
    for n in ("Last run check", "needs_attention"):
        assert n in html, n

def test_blocker_rules_wired():
    root = (Path(__file__).resolve().parents[1] / "plugin")
    sk = (root / "skills/report-blocker/SKILL.md").read_text()
    for n in ("nextStep", "never \"Role not recorded\"", "Company site, quick apply only", "transition"):
        assert n in sk, n
    assert "Next: " in (root / "skills/setup-dashboard/references/dashboard.html").read_text()


def test_upload_approval_wired():
    root = (Path(__file__).resolve().parents[1] / "plugin")
    html = (root / "skills/setup-dashboard/references/dashboard.html").read_text()
    for n in ("function uploadTodo", "Allow uploads of this resume", "Resume uploads paused", "uploadApproval:{version:v.version"):
        assert n in html, n
    assert '["standingUploadApproval","Allow resume uploads without asking","bool"]' not in html
    runner = (root / "agents/platform-runner.md").read_text()
    assert "lanes/{runId}_{laneId}" in runner and "heartbeatAt" in runner
    assert "jobhunt_workflow.py recover" in (root / "skills/run-pipeline/SKILL.md").read_text()


def test_interview_prep_wired():
    root = (Path(__file__).resolve().parents[1] / "plugin")
    for n in ('listen(db,"preps","preps")', "function prepDrawer", '"Prep pack"', "S.preps=[{"):
        assert n in HTML, n
    assert "jobhunt_prep.py plan" in (root / "skills/run-pipeline/SKILL.md").read_text()
    assert "`preps/{threadId}`" in (root / "skills/setup-dashboard/SKILL.md").read_text()


def test_inbox_drafts_first_and_count_badges_on_every_section():
    html = ((Path(__file__).resolve().parents[1] / "plugin") / "skills/setup-dashboard/references/dashboard.html").read_text()
    assert 'mailRank=m=>m.draftStatus==="proposed"?0:m.draftStatus==="approved"?1' in html
    assert "sort((a,b)=>mailRank(a)-mailRank(b)" in html
    assert "function navCounts(at)" in html
    for key in ("inbox:", "applications:", "referrals:", "accounts:", "platforms:", "answers:", "sync:", "queue:"):
        assert key in html.split("function navCounts(at)")[1].split("}}")[0]
    assert 'C[id]?h("span",{class:"badge"' in html


def test_answers_show_where_they_came_from_and_how_many_jobs_wait():
    html = HTML
    for s in ('FOUND_IN={resume:"from your resume",linkedin:"from your LinkedIn"}', "jobs wait", "function ansInput(r)", "Pick your answer"):
        assert s in html, s


def test_your_turn_lists_questions_drafts_and_linkedin_submits():
    for s in ('["attention","Your turn"]', 'to_submit:"filled, you submit"', '"I submitted it"', 'ansInput(x)',
              '["linkedinSubmit","LinkedIn Easy Apply: who presses Submit",["you","claude"]]', '!(a.status==="blocked"&&(a.waitingOn||[]).length)'):
        assert s in HTML, s
    assert "Needs attention" not in HTML


def test_old_rows_can_be_put_away():
    assert 'expired:"put away (old)"' in HTML and '"expired","resolved"]' in HTML


def test_written_answer_drafts_wait_for_approval():
    for s in ('r.kind==="essay"||r.draft', '"Approve this answer"', "It is used only after you approve it."):
        assert s in HTML, s


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_schedule_interval_keeps_zone_and_daytime_window(tmp_path):
    js = re.search(r"<script>(.*)</script>", HTML, re.S).group(1)
    pick = lambda name: re.search(rf"^(?:async )?function {name}\(.*?(?=^function |^async function |\Z)", js, re.S | re.M).group(0)
    harness = "\n".join(pick(n) for n in ("cronParts", "hourOf", "savedWindow", "cronFor", "hoursOf", "zoneOf", "dailyAt", "windowNote")) + """
const t=(a,b)=>{a=JSON.stringify(a);b=JSON.stringify(b);if(a!==b)throw new Error(a+" != "+b)};
const c=(n,cron,act)=>{const r=cronFor(n,cron,act);return r.cron||"ERR"};
t(c(4,"CRON_TZ=Europe/Berlin 7 9-21/2 * * *"),"CRON_TZ=Europe/Berlin 7 9-21/4 * * *");
t(c(1,"CRON_TZ=Europe/Berlin 7 9-21/2 * * *"),"CRON_TZ=Europe/Berlin 7 9-21 * * *");
t(c(24,"CRON_TZ=Europe/Berlin 7 9-21/2 * * *"),"CRON_TZ=Europe/Berlin 7 9 * * *");
t(c(6,"CRON_TZ=Asia/Calcutta 7 */2 * * *"),"CRON_TZ=Asia/Calcutta 7 */6 * * *");
t(c(2,"CRON_TZ=Asia/Kolkata 7 10 * * *","daytime"),"CRON_TZ=Asia/Kolkata 7 9-21/2 * * *");
t(c(2,"CRON_TZ=Asia/Kolkata 7 10 * * *",[9,21]),"CRON_TZ=Asia/Kolkata 7 9-21/2 * * *");
t(c(2,"CRON_TZ=Asia/Kolkata 7 10 * * *",{start:8,end:20}),"CRON_TZ=Asia/Kolkata 7 8-20/2 * * *");
t(c(2,"CRON_TZ=Asia/Kolkata 7 10 * * *","any time"),"CRON_TZ=Asia/Kolkata 7 */2 * * *");
t(c(2,"CRON_TZ=Asia/Kolkata 7 10 * * *",[21,2]),"ERR");
t(c(24,"CRON_TZ=Asia/Kolkata 15 10 * * *"),"CRON_TZ=Asia/Kolkata 15 10 * * *");
t(c(4,"0,30 9-21/2 * * *"),"ERR");t(c(4,"7 9-21/2 * * *"),"ERR");t(cronParts("CRON_TZ=X 7 */24 * * *"),null);
t(c(2,"CRON_TZ=Asia/Kolkata 7 10 * * *","9 AM to 9 PM"),"CRON_TZ=Asia/Kolkata 7 9-21/2 * * *");
t(c(2,"CRON_TZ=Asia/Kolkata 7 10 * * *","09:00\u201320:00"),"CRON_TZ=Asia/Kolkata 7 9-20/2 * * *");
t(c(2,"CRON_TZ=Asia/Kolkata 7 10 * * *","Daytime 08:00-20:00"),"CRON_TZ=Asia/Kolkata 7 8-20/2 * * *");
t(c(2,"CRON_TZ=Asia/Kolkata 7 10 * * *","mornings mostly"),"ERR");
t(c(24,"CRON_TZ=Asia/Kolkata 7 22 * * *",[21,2]),"CRON_TZ=Asia/Kolkata 7 22 * * *");
t(cronFor(2,"CRON_TZ=X 7 9 * * *",[9,9]).error.includes("empty"),true);
t(c(2,"CRON_TZ=X 7 9 * * *","9 to 5"),"ERR");t(cronFor(2,"CRON_TZ=X 7 9 * * *","9 to 5").error.includes("could not be read"),true);
t(cronFor(2,"CRON_TZ=X 7 9 * * *","21:00-02:00").error.includes("midnight"),true);t(c(2,"CRON_TZ=X 7 9 * * *","9:30 AM to 9 PM"),"CRON_TZ=X 7 10-21/2 * * *");
t(c(2,"CRON_TZ=X 7 9 * * *",[]),"CRON_TZ=X 7 */2 * * *");
t(c(2,"CRON_TZ=X 7 9 * * *","6 PM to 12 AM"),"CRON_TZ=X 7 18-23/2 * * *");
t(c(2,"CRON_TZ=X 7 9 * * *","Daytime only (09:00 to 21:00 in the user's timezone)"),"CRON_TZ=X 7 9-21/2 * * *");
t(c(2,"CRON_TZ=X 7 9 * * *","daytime only (08:00 to 20:00)"),"CRON_TZ=X 7 8-20/2 * * *");t(c(2,"CRON_TZ=X 7 9 * * *",{}),"CRON_TZ=X 7 */2 * * *");
t(c(2,"CRON_TZ=X 7 9 * * *",["9 AM","9 PM"]),"CRON_TZ=X 7 9-21/2 * * *");t(c(2,"CRON_TZ=X 7 9 * * *","00:00-24:00"),"CRON_TZ=X 7 */2 * * *");
t(c(24,"CRON_TZ=X 7 0-23/2 * * *"),"CRON_TZ=X 7 9 * * *");
t(cronFor(24,"CRON_TZ=X 7 8-20/2 * * *").keep,{activeHours:[8,20]});t(cronFor(4,"CRON_TZ=X 7 8-20/2 * * *").keep,{});t(cronFor(24,"CRON_TZ=X 7 */2 * * *","daytime").keep,{activeHours:null});t(c(4,"CRON_TZ=X 7 9-24/2 * * *"),"ERR");t(hoursOf("7 */3 * * 1-5"),3);t(hoursOf("CRON_TZ=X 7 9-21/2 * * 1-5"),2);t(hoursOf("7 9 * * 1-5"),null);
t(c(4,"7 3 * * 1-5"),"ERR");t(c(4,""),"ERR");t(c(4,"TZ=X 7 */2 * * *"),"ERR");
t(hoursOf("CRON_TZ=X 7 9-21/3 * * *"),3);t(hoursOf("CRON_TZ=X 7 * * * *"),1);t(hoursOf("7 9 * * *"),24);t(hoursOf(""),null);
t(zoneOf("7 9 * * *"),"UTC");t(zoneOf("CRON_TZ=Europe/Berlin 7 9 * * *"),"Europe/Berlin");
t(dailyAt("CRON_TZ=X 7 9 * * *"),"daily at 09:07");
t(windowNote("CRON_TZ=X 7 9-21/2 * * *"),", only between 09:00 and 21:59");t(windowNote("CRON_TZ=X 7 0-23/2 * * *"),"");
console.log("ok");
"""
    f = tmp_path / "c.js"
    f.write_text(harness)
    r = subprocess.run(["node", str(f)], capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.strip() == "ok", r.stderr
    assert "Asia/Calcutta" not in pick("cronFor") and "India Standard Time" not in js
    assert "{intervalHours:k,...r.keep}" in js and "ref.set({...S.sched,...d})" in js and "c.live" in js and "catch[- ]?up" in js and "S.schedBusy" in js


def _outreach_harness(tmp_path, body: str) -> subprocess.CompletedProcess:
    js = re.search(r"<script>(.*)</script>", HTML, re.S).group(1)
    pick = lambda name: re.search(rf"^function {name}\(.*?(?=^function |\Z)", js, re.S | re.M).group(0)
    consts = "\n".join(re.search(rf"^const {n}=[^\n]*", js, re.M).group(0) for n in ("OUT_KIND", "OUT_NOTE_MAX", "OUT_ON"))
    harness = """
const text=n=>n==null?"":n.nodeType===3?n.data:(n.kids||[]).map(text).join(" ");
const all=n=>n&&n.nodeType===1?[n,...n.kids.flatMap(all)]:[];
global.document={createElement:t=>({nodeType:1,tag:t,querySelectorAll:()=>[],kids:[],attrs:{},on:{},value:"",set className(v){this.attrs.class=v},
  addEventListener(k,f){this.on[k]=f},setAttribute(k,v){this.attrs[k]=v},append(c){this.kids.push(c);if(this.tag==="textarea"&&c.nodeType===3)this.value+=c.data}}),
  createTextNode:s=>({nodeType:3,data:s})};
const S={outreach:[],sels:{},profile:{}},saves=[],toasts=[];
const chip=s=>({nodeType:3,data:"["+s+"]"}),link=(u,t)=>({nodeType:3,data:t}),fmt=t=>String(t).slice(0,10);
const safeUrl=u=>/^https:\\/\\//.test(u||"")?u:null;let save=(c,id,d)=>{saves.push([c,id,d]);return Promise.resolve(true)};
const toast=m=>toasts.push(m),render=()=>{};
""" + consts + "\n" + "\n".join(pick(n) for n in ("h", "pickRow", "markActed", "keepTyping", "split", "outTodo", "outreachItem", "outreachView")) + """
const nodes=()=>outreachView().flatMap(all),btn=(l,i=0)=>nodes().filter(n=>n.tag==="button"&&text(n).trim()===l)[i];
const view=()=>outreachView().map(text).join(" ");
const open=id=>{S.sels={outreach:{key:id,at:0,open:true}}};
const item=()=>nodes().find(n=>n.attrs.class==="item");
(async()=>{
""" + body + """
console.log("ok")})().catch(e=>{console.error(e.message);process.exit(1)});
"""
    f = tmp_path / "o.js"
    f.write_text(harness)
    return subprocess.run(["node", str(f)], capture_output=True, text=True)


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_outreach_view_approves_only_the_text_shown(tmp_path):
    """Outreach sends use approvedBody, which only the panel writes, so approving must store the exact text shown."""
    r = _outreach_harness(tmp_path, """
let out=view();
for(const need of ["Recruiter outreach is off","No recruiters yet"])if(!out.includes(need))throw new Error("empty: missing "+need);
S.profile.outreachMode="on";if(view().includes("Recruiter outreach is off"))throw new Error("on still says off");
S.outreach=[
 {id:"li-a",recruiterName:"Sample Recruiter",recruiterHeadline:"Talent at Acme",company:"Acme",role:"ML Engineer",postUrl:"https://www.linkedin.com/posts/x",recruiterProfile:"https://www.linkedin.com/in/sample-r",channel:"linkedin",kind:"connect",connection:"none",draft:"Hi, saw your post.",draftStatus:"proposed",createdAt:"2026-12-01T00:00:00Z"},
 {id:"li-b",recruiterName:"Mail Recruiter",company:"Beta",role:"AI Engineer",postUrl:"https://www.linkedin.com/posts/y",channel:"email",kind:"email",address:"jobs@example.com",draft:"Hello",draftStatus:"proposed",draftNote:"Approve it again, please.",createdAt:"2026-12-02T00:00:00Z"},
 {id:"li-c",recruiterName:"Done Recruiter",company:"Gamma",channel:"linkedin",kind:"message",draftKind:"message",draft:"old",approvedBody:"Kept text",draftStatus:"approved",createdAt:"2026-11-01T00:00:00Z"}];
out=["li-a","li-b"].map(id=>{open(id);return view()}).join(" ");
for(const need of ["Sample Recruiter","Acme","ML Engineer","connection request","email to jobs@example.com","Approve it again, please.","2 waiting for you","Open the post"])
  if(!out.includes(need))throw new Error("sample: missing "+need);
if(outTodo().length!==2)throw new Error("todo count");
open("li-c");if(!nodes().some(n=>n.tag==="textarea"&&n.value==="Kept text"&&"disabled" in n.attrs))throw new Error("approved shows approvedBody, read-only");
const order=nodes().filter(n=>n.attrs.class==="pick").map(text);
if(!/Sample|Mail/.test(order[0])||/Done/.test(order[0]))throw new Error("waiting drafts first: "+order);
open("li-a");const bs=all(item());const ta=bs.find(n=>n.tag==="textarea");ta.value="  Edited note  ";
const click=l=>bs.find(n=>n.tag==="button"&&text(n).trim()===l).on.click();
click("Approve to send");await new Promise(r=>setTimeout(r,0));
if(JSON.stringify(saves[0])!==JSON.stringify(["outreach","li-a",{draft:"Edited note",approvedBody:"Edited note",approvedKind:"connect",approvedTo:"https://www.linkedin.com/in/sample-r",draftNote:"",draftStatus:"approved",approvedAt:saves[0][2].approvedAt}]))throw new Error("approve: "+JSON.stringify(saves));
saves.length=0;ta.value="   ";click("Approve to send");
if(saves.length||toasts.pop()!=="Write a message first")throw new Error("empty text was approved");
ta.value="x".repeat(OUT_NOTE_MAX+1);click("Approve to send");
if(saves.length||!/at most/.test(toasts.pop()))throw new Error("an over-long connection note was approved");
click("Skip");
if(JSON.stringify(saves[0])!==JSON.stringify(["outreach","li-a",{draftStatus:"rejected"}]))throw new Error("skip: "+JSON.stringify(saves));
saves.length=0;ta.value="Use \u2014 this";click("Approve to send");
if(saves.length||!/long dash/.test(toasts.pop()))throw new Error("a dash the send gate refuses was approved");
ta.value="Fine";S.outreach[0]={...S.outreach[0],draftStatus:"cancelled"};click("Approve to send");
if(saves.length||!/changed/.test(toasts.pop()))throw new Error("a draft cancelled meanwhile was approved");
S.outreach[0]={...S.outreach[0],draftStatus:"proposed",draftKind:"message"};click("Approve to send");
if(saves.length||!/changed/.test(toasts.pop()))throw new Error("a draft turned into another kind was approved");
delete S.outreach[0].draftKind;S.outreach[0].draftStatus="proposed";
saves.length=0;ta.value="Saved only";click("Save edits");
if(JSON.stringify(saves[0])!==JSON.stringify(["outreach","li-a",{draft:"Saved only"}]))throw new Error("save edits: "+JSON.stringify(saves));
saves.length=0;open("li-c");const done=all(item());
done.find(n=>n.tag==="button"&&text(n).trim()==="Take back approval").on.click();
if(JSON.stringify(saves[0])!==JSON.stringify(["outreach","li-c",{draftStatus:"proposed",approvedBody:"",approvedKind:"",approvedTo:"",approvedAt:""}]))throw new Error("take back: "+JSON.stringify(saves));
S.outreach[1].address="";open("li-b");const nomail=all(item());saves.length=0;
nomail.find(n=>n.tag==="button"&&text(n).trim()==="Approve to send").on.click();if(saves.length||!/no address/.test(toasts.pop()))throw new Error("an email with no address was approved");
S.outreach[2]={...S.outreach[2],draftStatus:"sent"};saves.length=0;done.find(n=>n.tag==="button"&&text(n).trim()==="Take back approval").on.click();if(saves.length)throw new Error("a stale take back wrote");
if(view().includes("no reply needed"))throw new Error("wrong chip");S.outreach.push({id:"li-d",recruiterName:"New",draftStatus:"none"});if(view().includes("[none]"))throw new Error("none chip shown");
S.profile.outreachMode=true;if(view().includes("Recruiter outreach is off"))throw new Error("true reads as off");
""")
    assert r.returncode == 0 and r.stdout.strip() == "ok", r.stderr + r.stdout


def test_outreach_section_wired():
    for n in ('["outreach","Outreach"]', 'listen(db,"outreach","outreach")', "outreach:outreachView", "outreach:outTodo().length",
              "outreach:[]", 'TITLES', "outTodo()"):
        assert n in HTML, n
    import importlib.util
    spec = importlib.util.spec_from_file_location("o", Path(__file__).resolve().parents[1] / "plugin/scripts/jobhunt_outreach.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for key in mod.PANEL_KEYS.values():
        assert f'["{key}"' in HTML, f"panel setting {key} missing"
    from jobhunt.gates.referral import CONNECT_NOTE_MAX
    assert f"const OUT_NOTE_MAX={CONNECT_NOTE_MAX}" in HTML
    skill = (Path(__file__).resolve().parents[1] / "plugin/skills/setup-dashboard/SKILL.md").read_text()
    assert "- `outreach/{id}`" in skill and "approvedBody" in skill.split("- `outreach/{id}`")[1].split("\n")[0]


def _telegram_harness(tmp_path, body: str) -> subprocess.CompletedProcess:
    js = re.search(r"<script>(.*)</script>", HTML, re.S).group(1)
    pick = lambda name: re.search(rf"^function {name}\(.*?(?=^function |\Z)", js, re.S | re.M).group(0)
    harness = """
const text=n=>n==null?"":n.nodeType===3?n.data:(n.kids||[]).map(text).join(" ");
global.document={createElement:t=>({nodeType:1,tag:t,querySelectorAll:()=>[],kids:[],attrs:{},on:{},value:"",set className(v){this.attrs.class=v},
  addEventListener(k,f){this.on[k]=f},setAttribute(k,v){this.attrs[k]=v},append(c){this.kids.push(c)}}),
  createTextNode:s=>({nodeType:3,data:s})};
const S={profile:{},meta:{}},toasts=[];const toast=m=>toasts.push(m);const fmt=t=>String(t).slice(0,10);
""" + "\n".join(pick(n) for n in ("h", "telegramCard")) + """
const view=()=>text(telegramCard());
(async()=>{
""" + body + """
console.log("ok")})().catch(e=>{console.error(e.message);process.exit(1)});
"""
    f = tmp_path / "t.js"
    f.write_text(harness)
    return subprocess.run(["node", str(f)], capture_output=True, text=True)


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_telegram_card_shows_status_switch_and_setup_without_a_token_field(tmp_path):
    r = _telegram_harness(tmp_path, """
let out=view();
for(const need of ["not linked","@BotFather","/newbot","jobhunt_telegram.py\\" setup","next run","password"])
  if(!out.includes(need))throw new Error("unlinked: missing "+need);
S.meta.telegram={linked:false,setupCommand:'python3 "/x/plugin/scripts/jobhunt_telegram.py" setup',checkedAt:"2026-12-19T06:00:00Z"};
if(!view().includes('python3 "/x/plugin/scripts/jobhunt_telegram.py" setup'))throw new Error("exact command not shown");
S.meta={telegram:{linked:true,bot:"sample_hunt_bot",folder:"/tmp/sample-tg",checkedAt:"2026-12-19T06:00:00Z"},telegramSentAt:"2026-12-19T06:05:00Z",telegramError:"Sample problem"};
out=view();
for(const need of ["Linked to @sample_hunt_bot","is on","last sent 2026-12-19","Telegram switch","/tmp/sample-tg","Sample problem"])if(!out.includes(need))throw new Error("linked: missing "+need);
S.profile.telegramMode="off";if(!view().includes("is off"))throw new Error("off not shown");
S.meta={telegram:{linked:true}};if(view().includes("@"))throw new Error("no bot name means no @");
const inputs=[];const walk=n=>{if(n&&n.nodeType===1){if(n.tag==="input"||n.tag==="textarea")inputs.push(n);n.kids.forEach(walk)}};walk(telegramCard());
if(inputs.length)throw new Error("the card must have no field to type a token into");
""")
    assert r.returncode == 0, r.stderr + r.stdout


def test_telegram_card_wired():
    for n in ('["telegramMode"', "telegramCard()"):
        assert n in HTML, n



@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_codex_panel_has_no_telegram_card_or_switch():
    root = Path(__file__).resolve().parents[1] / "plugin/codex-site"
    subprocess.run(["node", str(root / "build.mjs")], check=True, capture_output=True)
    page = (root / "dist/server/index.js").read_text()
    assert "alwaysCard(),telegramCard()" not in page and "telegramMode\\\",\\\"Telegram" not in page
    assert "Telegram: send each run" not in page


def _js_list(name: str):
    src = re.search(rf"^const {name}=(\[.*?\]);$", HTML, re.S | re.M).group(1)
    return json.loads(src)


def test_settings_have_their_own_section_and_every_field_has_one_home():
    groups = {g: [f[0] for f in fs] for g, fs in _js_list("PROFILE_GROUPS")}
    sections = _js_list("SETTINGS_SECTIONS")
    in_settings = [k for _, keys in sections for k in keys]
    assert len(in_settings) == len(set(in_settings)), "a setting is listed twice"
    # every Automation and Drive field is on Settings, every personal field stays on Profile
    assert set(in_settings) == set(groups["Automation"]) | set(groups["Drive and tracker"])
    for g in ("Identity", "Targeting", "Experience and pay"):
        assert not set(groups[g]) & set(in_settings), g
    for n in ('["settings","Settings"]', "settings:settingsView", 'settings:"Settings"', "settings:'"):
        assert n in HTML, n
    assert "under Automation" not in HTML and "Profile, under" not in HTML


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_profile_and_settings_views_render_and_save_only_their_own_fields(tmp_path):
    js = re.search(r"<script>(.*)</script>", HTML, re.S).group(1)
    pick = lambda name: re.search(rf"^function {name}\(.*?(?=^function |\Z)", js, re.S | re.M).group(0)
    consts = "\n".join(re.search(rf"^const {n}=.*?;$", js, re.M | re.S).group(0)
                       for n in ("PROFILE_GROUPS", "KNOWN", "SETTINGS_SECTIONS"))  # ALWAYS_KINDS comes with uploadCard
    harness = """
const text=n=>n==null?"":n.nodeType===3?n.data:(n.kids||[]).map(text).join(" ");
const all=n=>n&&n.nodeType===1?[n,...n.kids.flatMap(all)]:[];
global.document={createElement:t=>({nodeType:1,tag:t,querySelectorAll:()=>[],kids:[],attrs:{},on:{},value:"",checked:false,set className(v){this.attrs.class=v},
  addEventListener(k,f){this.on[k]=f},setAttribute(k,v){this.attrs[k]=v;if(k==="value")this.value=v;if(k==="checked")this.checked=true},append(c){this.kids.push(c)}}),
  createTextNode:s=>({nodeType:3,data:s})};
const updates=[],how=[];const S={profile:{name:"Sample Person",telegramMode:"off",outreachMode:"on",customFact:"x"},profileExists:false,meta:{},ready:{},
  dbh:{collection:()=>({doc:()=>({update:d=>{updates.push(d);how.push("update");return Promise.resolve()},set:d=>{updates.push(d);how.push("set");return Promise.resolve()}})})}};
const toast=()=>{},fmt=t=>String(t).slice(0,10),save=()=>Promise.resolve(true),OUT_ON=v=>v===true||["on","true","1","yes"].includes(String(v).toLowerCase());
""" + consts + "\n" + "\n".join(pick(n) for n in ("h", "uploadCard", "approveUploads", "isAlways", "setAlways", "alwaysCard",
                                                   "telegramCard", "formView", "profileView", "settingsView")) + """
(async()=>{
const ids=v=>v.flatMap(all).filter(n=>n.attrs&&n.attrs.id&&n.attrs.id.startsWith("pf_")).map(n=>n.attrs.id.slice(3));
const p=profileView(),s=settingsView();const pi=ids(p),si=ids(s);
for(const k of ["name","roles","totalExp","customFact"])if(!pi.includes(k))throw new Error("profile misses "+k);
for(const k of ["telegramMode","outreachMode","trackerSheetId","tailorResume"])if(!si.includes(k))throw new Error("settings misses "+k);
if(pi.some(k=>si.includes(k)))throw new Error("a field is on both pages");
const pt=p.map(text).join(" "),st=s.map(text).join(" ");
for(const need of ["Resume uploads","Save profile"])if(!pt.includes(need))throw new Error("profile: "+need);
for(const need of ["Always allow","Telegram","Save settings","Applying","Exploring"])if(!st.includes(need))throw new Error("settings: "+need);
const sel=all(s[0]).find(n=>n.attrs.id==="pf_telegramMode");if(!sel.kids.find(o=>o.attrs.value==="off"&&"selected" in o.attrs))throw new Error("saved off not selected");
const btn=v=>v.flatMap(all).find(n=>n.tag==="button"&&/^Save (profile|settings)$/.test(text(n).trim()));
await btn(s).on.click();if(updates.length)throw new Error("saved before the profile had loaded");
S.ready.profile=true;await btn(s).on.click();await btn(p).on.click();
if(!("telegramMode" in updates[0])||"name" in updates[0])throw new Error("settings save wrote other fields");
if(!("name" in updates[1])||"telegramMode" in updates[1])throw new Error("profile save wrote other fields");
// the first save creates the record; the second must merge into it, never replace what the first page saved
if(how.join()!=="set,update")throw new Error("second save replaced the record: "+how.join());
console.log("ok")})().catch(e=>{console.error(e.message);process.exit(1)});
"""
    f = tmp_path / "p.js"
    f.write_text(harness)
    r = subprocess.run(["node", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr + r.stdout


def test_sidebar_groups_put_related_pages_together_and_keep_every_page():
    groups = _js_list("GROUPS")
    pages = [p for _, items in groups for p, _ in items]
    views = re.search(r"^const VIEWS=\{(.*?)\};", HTML, re.M).group(1)
    view_ids = {k.split(":")[0] for k in views.split(",")}
    assert sorted(pages) == sorted(view_ids) and len(pages) == len(set(pages)), "every page once, none lost"
    where = {p: g for g, items in groups for p, _ in items}
    assert where["inbox"] == where["referrals"] == where["outreach"]  # messages and drafts
    assert where["queue"] == where["applications"] == where["documents"]  # jobs
    assert where["platforms"] == where["sync"] == where["accounts"]  # sites and the accounts on them
    assert where["profile"] == where["answers"]  # facts about you
    assert where["settings"] == where["schedule"] == where["memory"]  # how the hunt runs
    assert where["overview"] == where["attention"]
