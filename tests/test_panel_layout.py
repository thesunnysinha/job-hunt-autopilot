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
const mk=t=>({nodeType:1,tag:t,kids:[],attrs:{},on:{},value:"",set className(v){this.attrs.class=v},set innerHTML(v){},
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
    assert 'class="brand"' in header  # the Codex build adds its import button here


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
