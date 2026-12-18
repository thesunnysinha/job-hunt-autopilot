#!/usr/bin/env python3
"""Read a saved application form offline: python3 jobhunt_formscan.py scan|replay < input

scan    stdin is the form page's HTML. Prints {questions: [{label, type, options, required, name}]}: one entry per
        field a person would answer, in page order. Labels come from <label for>, a wrapping <label>, a fieldset
        legend, aria-labelledby, aria-label, a placeholder, or the text just before the field (chat-style screening
        questions). Radio and checkbox inputs sharing a name are one question; ARIA listboxes and radiogroups with
        role=option or role=radio children count as choice questions. Hidden fields and buttons are left out.
replay  stdin is {html, profile, answers}: profile and answers as for `jobhunt_answers.py match`. Runs the form
        through the answer bank and the `answer` gate with no browser, and prints per question
        {label, type, required, category, value, gate, reason, flags, needs} plus a summary saying whether every required
        question would get an allowed answer. Nothing is typed or sent anywhere.

Saved forms are for tests and debugging. Save the page before anything is typed, and remove anything personal.
Stdlib only for scan; replay needs pydantic (the gates).
"""
from __future__ import annotations

import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
SKIP_TEXT = {"script", "style", "noscript", "template", "svg"}
SKIP_INPUT = {"hidden", "submit", "button", "image", "reset"}
PLACEHOLDER_OPTION = re.compile(r"^\s*(select(\s+(one|an option|\.\.\.))?|choose(\s+one)?|--+.*|please select.*|)\s*$", re.I)


class Node:
    __slots__ = ("tag", "attrs", "children", "parent")

    def __init__(self, tag: str, attrs: dict, parent: "Node | None"):
        self.tag, self.attrs, self.children, self.parent = tag, attrs, [], parent

    def get(self, k: str, default: str = "") -> str:
        v = self.attrs.get(k)
        return default if v is None else v


class _Tree(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#root", {}, None)
        self.cur = self.root

    def handle_starttag(self, tag, attrs):
        node = Node(tag, {k: (v if v is not None else "") for k, v in attrs}, self.cur)
        self.cur.children.append(node)
        if tag not in VOID:
            self.cur = node

    def handle_startendtag(self, tag, attrs):
        self.cur.children.append(Node(tag, {k: (v if v is not None else "") for k, v in attrs}, self.cur))

    def handle_endtag(self, tag):
        n = self.cur
        while n is not None and n.tag != tag:
            n = n.parent
        if n is not None and n.parent is not None:
            self.cur = n.parent

    def handle_data(self, data):
        if data:
            self.cur.children.append(data)


def parse(html: str) -> Node:
    t = _Tree()
    t.feed(html)
    t.close()
    return t.root


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def text(node: Node, skip_controls: bool = False) -> str:
    out: list[str] = []

    def walk(n):
        for c in n.children:
            if isinstance(c, str):
                out.append(c)
            elif c.tag in SKIP_TEXT:
                continue
            elif skip_controls and (c.tag in ("input", "select", "textarea", "option") or c.get("role") in ("option", "listbox")):
                continue
            else:
                walk(c)
    walk(node)
    return _clean(" ".join(out))


def _iter(node: Node):
    for c in node.children:
        if isinstance(c, Node):
            yield c
            yield from _iter(c)


def _ancestor(node: Node, pred) -> Node | None:
    n = node.parent
    while n is not None:
        if pred(n):
            return n
        n = n.parent
    return None


def _hidden(node: Node) -> bool:
    n = node
    while n is not None:
        if "hidden" in n.attrs or n.get("aria-hidden") == "true" or re.search(r"display\s*:\s*none", n.get("style"), re.I):
            return True
        n = n.parent
    return False


class _Scan:
    def __init__(self, root: Node):
        self.root = root
        self.ids = {n.get("id"): n for n in _iter(root) if n.get("id")}
        self.label_for: dict[str, Node] = {}
        for n in _iter(root):
            if n.tag == "label" and n.get("for"):
                self.label_for.setdefault(n.get("for"), n)

    def by_ids(self, ids: str) -> str:
        return _clean(" ".join(text(self.ids[i], True) for i in ids.split() if i in self.ids))

    def own_label(self, n: Node) -> str:
        if n.get("id") and n.get("id") in self.label_for:
            t = text(self.label_for[n.get("id")], True)
            if t:
                return t
        wrap = _ancestor(n, lambda a: a.tag == "label")
        if wrap is not None:
            t = text(wrap, True)
            if t:
                return t
        if n.get("aria-labelledby"):
            t = self.by_ids(n.get("aria-labelledby"))
            if t:
                return t
        return _clean(n.get("aria-label"))

    def group_label(self, n: Node) -> str:
        fs = _ancestor(n, lambda a: a.tag == "fieldset" or a.get("role") in ("radiogroup", "group"))
        if fs is not None:
            if fs.get("aria-labelledby"):
                t = self.by_ids(fs.get("aria-labelledby"))
                if t:
                    return t
            if fs.get("aria-label"):
                return _clean(fs.get("aria-label"))
            legend = next((c for c in fs.children if isinstance(c, Node) and c.tag == "legend"), None)
            if legend is not None:
                return text(legend, True)
        return ""


def _required(n: Node, label: str) -> bool:
    return "required" in n.attrs or n.get("aria-required") == "true" or label.rstrip().endswith("*")


def _strip_star(label: str) -> str:
    return _clean(re.sub(r"\s*\*\s*$", "", label))


def scan(html: str) -> dict:
    root = parse(html)
    s = _Scan(root)
    questions: list[dict] = []
    groups: dict[str, dict] = {}
    last_text = ""

    def add(q: dict):
        q["required"] = q.get("required") or q["label"].rstrip().endswith("*")
        q["label"] = _strip_star(q["label"])
        if q["label"]:
            questions.append(q)

    def walk(node: Node):
        nonlocal last_text
        for c in node.children:
            if isinstance(c, str):
                continue
            if c.tag in SKIP_TEXT or _hidden(c):
                continue
            role = c.get("role")
            if c.tag in ("input", "select", "textarea"):
                t = (c.get("type") or "text").lower() if c.tag == "input" else c.tag
                if t in SKIP_INPUT:
                    continue
                if t in ("radio", "checkbox"):
                    name = c.get("name") or c.get("id")
                    opt = s.own_label(c) or c.get("value")
                    g = groups.get(name)
                    if g is None:
                        label = s.group_label(c)
                        g = {"label": label, "type": t, "options": [], "required": False, "name": name,
                             "_fallback": last_text, "_single": opt, "_node": c}
                        groups[name] = g
                        questions.append(g)
                    g["options"].append(_strip_star(opt))
                    g["required"] = g["required"] or _required(c, "")
                    last_text = ""
                    continue
                label = s.own_label(c) or _clean(c.get("placeholder")) or last_text or c.get("name")
                q = {"label": label, "type": t, "options": [], "required": _required(c, label), "name": c.get("name") or c.get("id")}
                if c.tag == "select":
                    q["options"] = [text(o) for o in _iter(c) if o.tag == "option" and not PLACEHOLDER_OPTION.match(text(o))
                                    and not (o.get("value") == "" and "value" in o.attrs)]
                add(q)
                last_text = ""
                continue
            if role in ("listbox", "radiogroup") and not any(x.tag in ("input", "select") for x in _iter(c)):
                opts = [text(o) for o in _iter(c) if o.get("role") in ("option", "radio") and not PLACEHOLDER_OPTION.match(text(o))]
                label = s.own_label(c) or last_text
                fld = _ancestor(c, lambda a: a.get("data-automation-id", "").startswith("formField"))
                if not label and fld is not None:
                    lab = next((x for x in _iter(fld) if x.tag == "label"), None)
                    label = text(lab, True) if lab is not None else ""
                add({"label": label, "type": "select" if role == "listbox" else "radio", "options": opts,
                     "required": _required(c, label), "name": c.get("id") or c.get("aria-labelledby")})
                last_text = ""
                continue
            if c.get("contenteditable") in ("true", "") and "contenteditable" in c.attrs or role == "textbox":
                label = s.own_label(c) or last_text or _clean(c.get("data-placeholder") or c.get("placeholder"))
                add({"label": label, "type": "textarea" if c.get("aria-multiline") == "true" else "text", "options": [],
                     "required": _required(c, label), "name": c.get("id") or c.get("name")})
                last_text = ""
                continue
            if c.tag in ("option", "button") or role in ("option", "button"):
                continue
            if c.tag in ("label", "legend"):  # their text is a label, never a question; a control inside still counts
                walk(c)
                continue
            if c.tag in ("p", "span", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "strong", "b"):
                own = _clean(" ".join(x for x in c.children if isinstance(x, str)))
                if own:
                    last_text = own
            walk(c)

    walk(root)
    out = []
    for q in questions:
        if "_node" in q:
            if not q["label"]:
                if len(q["options"]) == 1 and q["type"] == "checkbox":
                    q["label"], q["options"] = q["_single"], []
                else:
                    q["label"] = q["_fallback"] or q["name"] or ""
            q["required"] = q["required"] or q["label"].rstrip().endswith("*")
            q["label"] = _strip_star(q["label"])
            for k in ("_fallback", "_single", "_node"):
                q.pop(k, None)
            if not q["label"]:
                continue
        out.append(q)
    return {"questions": out}


GATE_FIELDS = ("total_exp", "ai_exp", "skill_years", "ctc_current", "ctc_expected", "ctc_min", "notice_days", "notice_rule", "locations",
               "deal_breakers", "mnc_relax", "max_exp_gap", "facts", "avoid_ats", "year_rounding", "quick_apply_only")


def replay(data: dict) -> dict:
    return replay_questions(scan(data.get("html") or "")["questions"], data.get("profile") or {}, data.get("answers") or [])


def replay_questions(questions: list[dict], profile: dict, saved_answers: list[dict]) -> dict:
    """Answer bank and answer gate over a list of {label, type, options, required} questions."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import jobhunt_answers as answers  # noqa: E402
    from jobhunt.gates import AnswerInput, answer_gate  # noqa: E402

    data = {"answers": saved_answers}
    matched = answers.match({"questions": questions, "answers": data.get("answers") or [], "profile": profile})
    gate_profile = {k: profile[k] for k in GATE_FIELDS if k in profile}
    gate_profile["facts"] = {**(profile.get("facts") or {}), **matched["facts"]}
    gate_profile["skill_years"] = {**(profile.get("skill_years") or {}), **matched.get("skill_years", {})}
    rows = []
    for q, r in zip(questions, matched["results"], strict=False):
        row = {"label": q["label"], "type": q["type"], "required": q["required"], "category": r["category"],
               "value": None, "gate": None, "reason": None, "flags": [], "needs": r["needs"]}
        if q["type"] == "file":
            row["needs"] = "upload"
        elif r["proposal"]:
            row["value"] = r["proposal"]["value"]
            try:
                d = answer_gate(AnswerInput(profile=gate_profile, proposal=r["proposal"]))
                row["gate"] = "allow" if d.allow else "deny"
                row["reason"] = None if d.allow else (d.reasons[0] if d.reasons else "denied")
                row["flags"] = list(d.flags)
            except Exception as exc:  # a profile the gate cannot read is a deny, never a pass
                row["gate"], row["reason"] = "deny", f"gate input invalid: {str(exc).splitlines()[0][:200]}"
        rows.append(row)
    blocking = [r["label"] for r in rows if r["required"] and r["needs"] != "upload" and r["gate"] != "allow"]
    return {
        "questions": rows,
        "summary": {"total": len(rows), "allowed": sum(1 for r in rows if r["gate"] == "allow"),
                    "denied": sum(1 for r in rows if r["gate"] == "deny"),
                    "needs_answer": [r["label"] for r in rows if r["needs"] == "answer"],
                    "users_step": [r["label"] for r in rows if r["needs"] == "user"],
                    "uploads": [r["label"] for r in rows if r["needs"] == "upload"],
                    "blocking": blocking, "would_submit": not blocking},
    }


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] not in ("scan", "replay"):
        print("usage: jobhunt_formscan.py scan|replay < input", file=sys.stderr)
        return 2
    raw = sys.stdin.read()
    if argv[1] == "scan":
        print(json.dumps(scan(raw), ensure_ascii=False))
        return 0
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("input must be an object")
    except ValueError as exc:
        print(json.dumps({"ok": False, "error": str(exc)[:300]}))
        return 2
    print(json.dumps(replay(data), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
