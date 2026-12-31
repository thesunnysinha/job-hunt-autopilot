"""The panel's layout: five places, their pages, and what each list shows."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

DASH = Path(__file__).resolve().parents[1] / "plugin/skills/setup-dashboard/references/dashboard.html"
HTML = DASH.read_text()
JS = re.search(r"<script>(.*)</script>", HTML, re.S).group(1)
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="node not installed")

DOM = """
const text=n=>n==null?"":n.nodeType===3?n.data:(n.kids||[]).map(text).join(" ");
const all=n=>n&&n.nodeType===1?[n,...n.kids.flatMap(all)]:[];
const mk=t=>({nodeType:1,tag:t,querySelectorAll:()=>[],kids:[],attrs:{},on:{},value:"",set className(v){this.attrs.class=v},set innerHTML(v){},
  addEventListener(k,f){this.on[k]=f},setAttribute(k,v){this.attrs[k]=v},append(...c){this.kids.push(...c)},
  replaceChildren(...c){this.kids=c}});
const els={};
global.document={createElement:mk,createElementNS:(_,t)=>mk(t),createTextNode:s=>({nodeType:3,data:s}),getElementById:id=>els[id]||(els[id]=mk("div"))};
"""


def function(name):
    return re.search(rf"^function {name}\(.*?(?=^function |^const |^let |^/\* |^\(function |\Z)", JS, re.S | re.M).group(0)


def const(name):
    return re.search(rf"^const {name}=[^\n]*", JS, re.M).group(0)


def run_node(tmp_path, body):
    f = tmp_path / "t.js"
    f.write_text(DOM + body)
    r = subprocess.run(["node", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr + r.stdout
    return r.stdout


def test_five_places_hold_every_page():
    groups = json.loads(const("GROUPS").split("=", 1)[1].rstrip(";"))
    assert [(g, [p for p, _ in items]) for g, items in groups] == [
        ("Today", ["attention", "overview"]),
        ("Jobs", ["applications", "queue", "documents"]),
        ("Messages", ["inbox", "referrals", "outreach"]),
        ("Insights", ["insights"]),
        ("Setup", ["platforms", "sync", "accounts", "profile", "answers", "settings", "schedule", "memory"]),
    ]


def test_your_turn_opens_first():
    assert 'tab:"attention"' in JS


def test_header_keeps_the_ids_the_script_writes_to():
    header = HTML.split("<body>")[1].split("<script>")[0]
    assert '<div class="side"' not in header and "<aside" not in header
    for i in ("nav", "sub", "main", "cmdbtn", "themebtn", "conn", "dot", "nextrun", "ver"):
        assert f'id="{i}"' in header, i
    assert 'class="brand"' in header


@needs_node
def test_nav_shows_the_places_and_the_pages_of_the_current_one(tmp_path):
    run_node(tmp_path, """
const S={tab:"queue"};const $=id=>document.getElementById(id);
const goTo=id=>{S.tab=id;nav()};
const attention=()=>({n:4}),navCounts=()=>({attention:4,queue:2,inbox:1,referrals:1});
""" + "\n".join([const("ICONS"), const("GROUPS"), const("PLACE_ICONS"), const("placeOf")]
                   + [function(n) for n in ("h", "svg", "icon", "nav")]) + """
const buttons=id=>$(id).kids.filter(n=>n.tag==="button");
const eq=(a,b)=>{if(JSON.stringify(a)!==JSON.stringify(b))throw new Error(JSON.stringify(a)+" != "+JSON.stringify(b))};
const names=id=>buttons(id).map(b=>text(b).replace(/\\s+/g," ").trim());
nav();
eq(names("nav"),["Today 4","Jobs","Messages 2","Insights","Setup"]);
eq(names("sub"),["Applications","Queue 2","Documents"]);
eq(buttons("nav").map(b=>b.attrs["aria-current"]||null),[null,"page",null,null,null]);
buttons("nav")[3].on.click();eq(S.tab,"insights");eq(names("sub"),[]);
buttons("nav")[1].on.click();eq(S.tab,"queue");  // a place reopens the page you last had there
""")


DESK_AT = """
const at={ans:[{id:"q1",question:"Sample question",jobs:["a","b"]}],
  jobs:[{id:"j1",company:"Acme",role:"Engineer",status:"blocked",blockedKind:"captcha"},{id:"j2",company:"Globex",status:"to_submit"}],
  up:{version:"v1"},mail:[{id:"m1",fromName:"Sample Sender",subject:"Hello"}],outr:[{id:"o1",recruiterName:"Sample Recruiter"}],
  refs:[{id:"r1",company:"Initech"}],hand:[{id:"h1",site:"example.com",kind:"login"}],bad:[{id:"p1",name:"Board"}],
  sync:Array.from({length:8},(_,i)=>({platform:{id:"p2",name:"Other board"},label:"Step "+i})),
  chk:{id:"run1",check:{status:"warn"}},nosched:1};
at.checks=[at.jobs[0]];
at.n=at.ans.length+at.jobs.length+1+at.mail.length+at.outr.length+at.refs.length+at.hand.length+at.bad.length+at.sync.length+1+at.nosched;
"""


@needs_node
def test_your_turn_has_one_row_for_everything_the_badge_counts(tmp_path):
    run_node(tmp_path, DESK_AT + """
const STATUS_LABEL={to_submit:"filled, you submit",blocked:"blocked"},HANDOFF_LABEL={login:"Sign in needed",other:"Needs you"};
""" + "\n".join([const("isCheck"), const("DESK_GROUPS"), function("deskRows")]) + """
const rows=deskRows(at);
if(rows.length!==at.n)throw new Error(rows.length+" rows for "+at.n);
if(new Set(rows.map(r=>r.key)).size!==rows.length)throw new Error("keys repeat");
const order=[...new Set(rows.map(r=>r.group))];
if(JSON.stringify(order)!==JSON.stringify(DESK_GROUPS))throw new Error(order.join());
""")


@needs_node
def test_a_list_shows_the_chosen_item_beside_it(tmp_path):
    run_node(tmp_path, """
const S={sels:{}};let renders=0;const render=()=>{renders++},scrollTo=()=>{},matchMedia=()=>({matches:true}),scrollY=0;
""" + const("ONE_PANE") + "\n" + "\n".join(function(n) for n in ("h", "pickRow", "keepTyping", "split", "openItem", "backToList")) + """
const rows=["a","b"].map(k=>({key:k,group:"G",title:"Title "+k,sub:"sub "+k,tag:"tag",detail:()=>h("p",{},"Detail "+k)}));
const pane=v=>text(all(v).find(n=>(n.attrs.class||"").includes("detail-pane")));
let v=split("desk",rows);
if(!pane(v).includes("Detail a")||pane(v).includes("Detail b"))throw new Error(pane(v));
all(v).find(n=>n.tag==="button"&&text(n).includes("Title b")).on.click();
v=split("desk",rows);
if(!pane(v).includes("Detail b")||renders!==1||!v.attrs.class.includes("open"))throw new Error("not opened");
all(v).find(n=>n.tag==="button"&&text(n).includes("Back")).on.click();
if(split("desk",rows).attrs.class.includes("open"))throw new Error("still open");
""")


def test_whats_new_shows_on_the_page_that_opens_first():
    assert 'S.tab==="attention"||S.tab==="overview"?whatsNew():null' in HTML


@needs_node
def test_applications_is_a_list_with_a_box_to_add_a_job_link(tmp_path):
    run_node(tmp_path, """
const saves=[],toasts=[];
const S={sels:{},queue:[],f:{status:"all",platform:"all",q:""},apps:[
  {id:"a1",company:"Acme",role:"Engineer",status:"applied",date:"2026-01-02"},
  {id:"a2",company:"Globex",role:"Analyst",status:"to_submit",date:"2026-01-01"}]};
const $=id=>document.getElementById(id),render=()=>{},scrollTo=()=>{},toast=m=>toasts.push(m),uid=p=>p+"1";
const save=(c,id,d)=>{saves.push([c,id,d]);return Promise.resolve(true)};
const chip=s=>h("span",{},STATUS_LABEL[s]||s),appBody=a=>[h("p",{},"Detail of "+a.company)],isAttn=()=>false;
""" + "\n".join([const("STATUS_LABEL"), const("FILTER_LABEL"), const("REPLY_LABEL"), const("day"), const("safeUrl")]
                   + [function(n) for n in ("h", "pickRow", "keepTyping", "split", "addToQueue", "addLinkBox", "filtered", "appList", "applicationsView")]) + """
const v=applicationsView(),nodes=()=>v.flatMap(all),words=v.map(text).join(" ");
for(const need of ["to submit 1","Acme","Detail of Acme"])if(!words.includes(need))throw new Error("missing "+need+": "+words);
if(words.includes("to_submit"))throw new Error("raw status shown");
const url=nodes().find(n=>n.tag==="input"&&n.attrs.id==="addurl"),add=nodes().find(n=>n.tag==="button"&&text(n).includes("Add to queue"));
url.value="not a link";add.on.click();if(saves.length)throw new Error("saved a bad link");
url.value="https://example.com/jobs/1";add.on.click();
if(saves.length!==1||saves[0][0]!=="queue"||saves[0][2].status!=="pending")throw new Error(JSON.stringify(saves));
""")


@needs_node
def test_approving_a_reply_from_the_inbox_list_keeps_the_text_shown(tmp_path):
    run_node(tmp_path, """
const saves=[];const S={sels:{},preps:[],inbox:[
  {id:"m1",fromName:"Sample Sender",subject:"Hello",draft:"Old text",draftStatus:"proposed",receivedAt:"2026-01-02T10:00"},
  {id:"m2",fromName:"Other Sender",subject:"News",draftStatus:"none",receivedAt:"2026-01-03T10:00"}]};
const render=()=>{},scrollTo=()=>{},toast=()=>{},chip=s=>h("span",{},s),link=()=>null,upcoming=()=>[];
const save=(c,id,d)=>{saves.push([c,id,d]);return Promise.resolve(true)};
""" + "\n".join([const("MAIL_CAT"), const("mailDate"), const("mailRank"), const("prepOf"), const("safeUrl")]
                   + [function(n) for n in ("h", "pickRow", "keepTyping", "split", "inboxView", "mailBody")]) + """
const nodes=inboxView().flatMap(all),titles=nodes.filter(n=>n.attrs.class==="pick").map(text);
if(!titles[0].includes("Sample Sender"))throw new Error("waiting drafts come first: "+titles);
const ta=nodes.find(n=>n.tag==="textarea");ta.value="  New text  ";
nodes.find(n=>n.tag==="button"&&text(n).trim()==="Approve to send").on.click();
const [c,id,d]=saves[0];if(saves.length!==1||c!=="inbox"||id!=="m1"||d.approvedBody!=="New text"||d.draftStatus!=="approved")throw new Error(JSON.stringify(saves));
""")


@needs_node
def test_a_platform_is_one_row_that_opens_to_its_fields(tmp_path):
    run_node(tmp_path, """
const S={openPlats:{}},saves=[];const chip=s=>h("span",{},s),toast=()=>{},del=()=>{},confirmDel=()=>false;
const save=(c,id,d)=>{saves.push([c,id,d]);return Promise.resolve(true)};
""" + "\n".join([const("fmt")] + [function(n) for n in ("h", "platformCard")]) + """
let v=platformCard({id:"p1",name:"Sample Board",loginStatus:"ok"});
const head=all(v).find(n=>n.tag==="summary");
if(v.tag!=="details"||!text(head).includes("Sample Board")||"open" in v.attrs)throw new Error("not a closed row");
if(!all(head).some(n=>n.attrs.type==="checkbox"))throw new Error("enabled switch is not on the row");
if(!all(v).some(n=>n.tag==="button"&&text(n).includes("Save changes")))throw new Error("no save");
v.open=true;v.on.toggle({target:v});if(!("open" in platformCard({id:"p1",name:"Sample Board"}).attrs))throw new Error("a live update closed it");
""")


@needs_node
def test_table_cells_carry_their_column_name_for_phones(tmp_path):
    run_node(tmp_path, function("labelCells") + """
const cell=t=>({textContent:t,attrs:{},setAttribute(k,v){this.attrs[k]=v}});
const cells=[cell("Acme"),cell("2026-01-02"),cell("")];
const table={querySelectorAll:q=>q==="thead th"?[cell("Company"),cell("Date"),cell("")]:q==="tbody tr"?[{children:cells}]:[]};
labelCells({querySelectorAll:()=>[table]});
const got=JSON.stringify(cells.map(c=>c.attrs));
if(got!==JSON.stringify([{"data-label":"Company"},{"data-label":"Date","data-nowrap":""},{"data-label":""}]))throw new Error(got);
""")


def test_settings_use_switches_and_say_when_something_is_unsaved():
    for s in ('class:"switch"', 'class:"savebar"', "Not saved yet"):
        assert s in JS, s


def test_the_codex_import_button_lives_in_settings():
    ui = (DASH.parents[3] / "codex-site/import-ui.js").read_text()
    assert '.brand' not in ui and "S.extras" in ui
    assert '...(S.extras||[]).map(f=>f())' in function("settingsView")


def test_each_place_and_desk_group_has_its_own_colour():
    for place in ("today", "jobs", "messages", "insights", "setup"):
        assert f"--a-{place}:" in HTML, place
    assert '"data-place":g' in function("nav")
    assert "DESK_AREA" in function("split")


def test_no_side_bar_marks_the_selected_row():
    assert "inset 2px 0 0" not in HTML


@needs_node
def test_the_list_keeps_its_scroll(tmp_path):
    run_node(tmp_path, function("keepScroll") + """
const S={sels:{inbox:{top:240}}};const p={scrollTop:0,getAttribute:()=>"inbox"};
keepScroll({querySelectorAll:()=>[p]});if(p.scrollTop!==240)throw new Error(p.scrollTop);
""")


@needs_node
def test_nothing_the_user_did_not_choose_opens_itself(tmp_path):
    run_node(tmp_path, function("pickRow") + """
const rows=k=>k.map(key=>({key}));const st={key:null,open:false};
const is=(r,k)=>{if((r&&r.key)!==k)throw new Error((r&&r.key)+" != "+k)};
is(pickRow(rows(["a","b"]),st),"a");                       // a first showing opens the top item
is(pickRow(rows(["new","a","b"]),st),"a");                 // a new arrival does not steal the selection
st.open=true;is(pickRow(rows(["new","b"]),st),undefined);  // gone: its neighbour does not take its place
if(st.open)throw new Error("a phone would hide the list behind nothing");
is(pickRow(rows(["new","b"]),st),undefined);
is(pickRow([],st),undefined);
is(pickRow(rows(["a"]),st),"a");                           // the same item coming back is shown again
""")


@needs_node
def test_unsaved_typing_belongs_to_one_record(tmp_path):
    run_node(tmp_path, function("keepTyping") + """
const field=(keep,value,disabled)=>({value,disabled,getAttribute:n=>n==="data-keep"?keep:null,addEventListener(k,f){this.input=f}});
const typed={};const show=(...f)=>{keepTyping({querySelectorAll:q=>{if(q!=="[data-keep]")throw new Error(q);return f}},typed);return f};
const type=(f,v)=>{f.value=v;f.input()};
const [a,b]=show(field("link:a",""),field("link:b",""));type(a,"for A");
const [a2,b2]=show(field("link:a",""),field("link:b",""));
if(a2.value!=="for A"||b2.value!=="")throw new Error("leaked: "+a2.value+"|"+b2.value);
if(show(field("link:a","saved by a run"))[0].value!=="saved by a run")throw new Error("overwrote a newer value");
type(show(field("mail:m","saved"))[0],"unsaved");
if(show(field("mail:m","saved",true))[0].value!=="saved")throw new Error("a locked draft shows text that will not be sent");
""")


def test_every_field_in_an_open_item_names_its_record():
    for name, keys in {"outreachItem": ['"out:"+o.id'], "refBody": ['"ref:"+a.id', '"link:"+a.id'],
                       "mailBody": ['"mail:"+m.id'], "replyBox": ['"note:"+a.id'], "ansInput": ['"ans:"+r.id']}.items():
        body = re.search(rf"^function {name}\(.*?(?=^function )", JS, re.S | re.M).group(0)
        for key in keys:
            assert f'"data-keep":{key}' in body, (name, key)


@needs_node
def test_a_filter_change_picks_afresh(tmp_path):
    run_node(tmp_path, function("startOver") + """
const S={sels:{apps:{key:"a",open:true,top:90}}};startOver("apps");startOver("missing");
const st=S.sels.apps;if(st.key!==null||st.open||st.top)throw new Error(JSON.stringify(st));
""")


@needs_node
def test_opening_a_row_keeps_your_place(tmp_path):
    run_node(tmp_path, const("ONE_PANE") + "\n" + function("openItem") + function("backToList") + """
let phone=true,y=640,top=100,jumped=0;const render=()=>{};const matchMedia=()=>({matches:phone});
Object.defineProperty(global,"scrollY",{get:()=>y});const scrollTo=(_,to)=>{y=to};
global.getComputedStyle=()=>({scrollMarginTop:"62px"});
document.querySelector=()=>({getBoundingClientRect:()=>({top}),scrollIntoView:()=>{jumped++}});
const st={};openItem(st,"a");if(y!==0||st.key!=="a"||!st.open)throw new Error("phone open "+y);
backToList(st);if(y!==640||st.open)throw new Error("back lost the place: "+y);
phone=false;y=300;openItem(st,"b");if(jumped||y!==300)throw new Error("moved a page that already shows the item");
top=-200;openItem(st,"c");if(jumped!==1)throw new Error("the new item opens part-way down");
""")
