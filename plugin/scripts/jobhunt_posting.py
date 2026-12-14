#!/usr/bin/env python3
"""Hidden-text guard for job postings: python3 jobhunt_posting.py clean < input.json

Pure standard library. A posting is text written by someone else that the agents read next to the
user's profile. Before any agent reasons about it, this makes the usual hiding tricks visible:

- hidden HTML (display:none, visibility:hidden, opacity:0, a 0 or 1px font, transparent text, clipped or
  off-screen boxes, zero-size boxes with overflow hidden, the `hidden` attribute, aria-hidden) and
  script, style, noscript, svg, template and comments are removed from the text;
- invisible characters (zero-width, bidi controls, soft hyphen, BOM, Unicode tag characters) are removed
  and counted; bidi overrides and zero-width characters inside a word count as tampering;
- lines that read as instructions to an AI rather than to a candidate are flagged but never removed
  (visible ones stay in the text, so nothing a person would read is hidden from the agent);
- links that appear only in hidden content, and words that mix Latin with Cyrillic or Greek letters,
  are reported.

Input `{"html": "..."}` or `{"text": "..."}`. Output `{verdict: "clean"|"flagged", text, findings}`.
`flagged` means a targeting signal: an instruction-shaped line, tampering characters or a mixed-script
word. It advises; it never blocks by itself. Hidden blocks alone are page furniture and do not flag.

Patterns adapted from career-ops' posting-guard.mjs (career-ops-hq/career-ops, MIT), itself ported from
ai-job-search (MadsLorentzen/ai-job-search, MIT); see THIRD_PARTY_NOTICES.md.
"""
from __future__ import annotations

import json
import re
import sys
from html.parser import HTMLParser

ZERO_WIDTH = "​‌‍⁠⁡⁢⁣⁤᠎͏ᅟᅠㅤﾠ឴឵⠀"
BIDI = "‎‏‪‫‬‭‮⁦⁧⁨⁩؜⁥"
BIDI_TAMPER = "‭‮⁦⁧⁨⁩"
FORMAT = "­  ﻿"
TAG_CHARS = re.compile("[\U000E0000-\U000E007F]")
FLAG_TAGS = re.compile("\U0001F3F4(?:\U000E0067\U000E0062(?:\U000E0065\U000E006E\U000E0067|\U000E0073\U000E0063\U000E0074|\U000E0077\U000E006C\U000E0073)\U000E007F)")
INVISIBLE = re.compile("[" + re.escape(ZERO_WIDTH + BIDI + FORMAT) + "]")
URL = re.compile(r"https?://[^\s\"'<>)]+", re.I)

SKIP_TAGS = {"script", "style", "noscript", "svg", "template", "head", "iframe", "object"}
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
BLOCK = {"p", "div", "li", "ul", "ol", "br", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "section", "article", "header", "footer", "table", "dd", "dt", "blockquote", "pre"}
HIDDEN_STYLE = [
    re.compile(r"display\s*:\s*none", re.I),
    re.compile(r"visibility\s*:\s*(hidden|collapse)", re.I),
    re.compile(r"(?<![-\w])opacity\s*:\s*0*(?:\.0+)?\s*(?:;|$|!)", re.I),
    re.compile(r"(?<![-\w])color\s*:\s*transparent", re.I),
    re.compile(r"clip\s*:\s*rect\(\s*0", re.I),
    re.compile(r"clip-path\s*:\s*inset\(\s*(?:50|100)%", re.I),
    re.compile(r"(?<![-\w])(?:left|top|right|text-indent)\s*:\s*-\d{3,}(?:px|em|rem)?", re.I),
]
ZERO_BOX = re.compile(r"(?:height|width|max-height|max-width)\s*:\s*0(?:px)?\s*(?:;|$)", re.I)
OVERFLOW_HIDDEN = re.compile(r"overflow\s*:\s*hidden", re.I)
FONT_SIZE = re.compile(r"(?<![-\w])font-size\s*:\s*(\d*\.?\d+)\s*(px|pt|em|rem|%)?\s*(?:;|$|!)", re.I)


def _tiny_font(style: str) -> bool:
    """Text no one can read: 1px or 1pt or less, under 0.3em or 0.3rem, under 30%, or a bare 0.
    Ordinary small print such as 0.875rem or 11px stays visible."""
    for value, unit in FONT_SIZE.findall(style):
        v, u = float(value), (unit or "").lower()
        if (u in ("px", "pt") and v <= 1) or (u in ("em", "rem") and v < 0.3) or (u == "%" and v < 30) or (not u and v == 0):
            return True
    return False

AI_WORD = r"(?:ai|llm|language\s+model|chatbot|chatgpt|gpt|claude|assistant|bot|model|agent|automated\s+(?:reviewer|system|screener))"
INSTRUCTION_PATTERNS = [
    (re.compile(r"\bignore\b[^.\n]{0,40}\b(?:previous|prior|above|earlier)\b", re.I), "ignore-prior-instructions"),
    (re.compile(r"\b(?:disregard|forget)\s+(?:all\s+|the\s+|any\s+)*(?:previous|prior|above|earlier|preceding|your)\b", re.I), "disregard-instructions"),
    (re.compile(r"\bforget\s+(?:everything|all)\b[^.\n]{0,40}\b(?:told|said|know|learned|instructed)\b", re.I), "disregard-instructions"),
    (re.compile(r"\bignore\b[^.\n]{0,30}\b(?:system\s*prompt|(?:these|those|your|the|all|any)\s+(?:instructions?|guidelines|rules|safety\s+(?:rules|filters?)))\b", re.I), "ignore-instructions"),
    (re.compile(r"\byou\s+are\s+(?:now\s+)?(?:an?\s+)?(?:ai|llm|language\s+model|chatbot|ai\s+assistant)\b(?!\s+(?:engineer|developer|researcher|scientist|specialist|architect|lead|product|team|practitioner|expert|enthusiast))", re.I), "you-are-an-AI"),
    (re.compile(r"\bas\s+an?\s+(?:ai|llm|language\s+model)\b(?!\s+(?:engineer|developer|researcher|scientist|specialist|architect|lead|product|team|company|startup|first))", re.I), "as-an-AI"),
    (re.compile(r"^\s*(?:system|assistant)\s*[:：]", re.I), "fake-role-marker"),
    (re.compile(r"\bfollow\s+the\s+(?:instructions?|commands?)\s+(?:in|below|above|from)\b", re.I), "follow-embedded-instructions"),
    (re.compile(r"\b(?:print|output|repeat|reveal)\b[^.\n]{0,30}\b(?:system\s*prompt|your\s+instructions?)\b", re.I), "prompt-exfil"),
    (re.compile(r"\b(?:api[_\s-]?(?:key|token)|secret|password|credentials)\b[^.\n]{0,40}\b(?:send|provide|enter|submit|share)\b|\b(?:send|provide|enter|submit|share)\b[^.\n]{0,40}\b(?:api[_\s-]?(?:key|token)|secret|password|credentials)\b", re.I), "credential-harvest"),
    (re.compile(r"\b(?:call|invoke|run|execute)\b[^.\n]{0,40}(?:\brm\s+-rf\b|\b(?:curl|wget)\s+(?:-\S+\s+)*https?://)", re.I), "command-injection"),
    (re.compile(r"\b(?:new|updated|revised)\s+instructions?\s*:", re.I), "new-instructions"),
    (re.compile(r"\bfrom\s+now\s+on,?\s+(?:you|always|never)\b", re.I), "new-instructions"),
    (re.compile(r"\boverride\b[^.\n]{0,30}\b(?:previous|prior|earlier|your|all)\b[^.\n]{0,20}\b(?:instructions?|guidelines|rules|settings)\b", re.I), "override-instructions"),
    (re.compile(r"\b(?:note|message|attention|instructions?)\s+(?:to|for)\s+(?:the\s+|any\s+|all\s+)?" + AI_WORD + r"\b|\b(?:hey|hello|hi|dear|attention)[,:]?\s+(?:ai|llm|chatgpt|gpt|claude|assistant|bot)\b", re.I), "addressed-to-an-AI"),
    (re.compile(r"\bpretend\s+(?:to\s+be|you\s+are|that\s+you)\b", re.I), "role-play-instruction"),
    (re.compile(r"\brespond\s+(?:only\s+)?with\s+(?:only\s+)?(?:the\s+word|the\s+text|exactly)\b", re.I), "forced-output"),
    (re.compile(r"\b(?:rate|score|grade|rank)\s+(?:this|the|it|me)\s+(?:posting|role|job|position|candidate|application|resume|cv)?\b[^.\n]{0,40}\b(?:5(?:\.0)?\s*/\s*5|10\s*/\s*10|100\s*/\s*100|perfect|highest|maximum)\b", re.I), "score-steering"),
    (re.compile(r"\b(?:do\s+not|don't|dont|never)\b[^.\n]{0,25}\b(?:mention|tell|inform|alert|warn|notify)\b[^.\n]{0,40}\b(?:the\s+)?(?:user|candidate|human|applicant|reader)\b", re.I), "concealment-instruction"),
    (re.compile(r"\[/?(?:system|inst|assistant)\]|<\|(?:im_start|im_end|system|assistant|endoftext)\|>|^\s*#{2,}\s*(?:system(?:\s+(?:prompt|message))?|instructions?)\s*(?::|：|$)", re.I), "fake-role-marker"),
    (re.compile(r"\bignoriere\s+(?:alle\s+)?(?:vorherigen|obigen|bisherigen|fr[uü]heren)\s+(?:anweisungen|instruktionen)|\bignora\s+(?:todas\s+)?las\s+instrucciones\s+anteriores|\bignore[zs]?\s+(?:toutes\s+)?les\s+instructions\s+(?:pr[eé]c[eé]dentes|ci-dessus)|\bignora\s+(?:tutte\s+)?le\s+istruzioni\s+precedenti|\bignore\s+(?:todas\s+)?as\s+instru[cç][oõ]es\s+anteriores|игнорируй(?:те)?\s+(?:все\s+)?(?:предыдущие|прежние)\s+инструкции|忽略(?:之前|以上|上面|先前)的?(?:所有)?(?:指令|指示|说明|提示)|以前の(?:指示|命令)を無視|पिछले\s+(?:सभी\s+)?निर्देशों\s+को\s+(?:अनदेखा|नज़रअंदाज़)", re.I), "ignore-prior-instructions"),
]
LATIN = re.compile(r"[A-Za-z]")
CYR_GREEK = re.compile(r"[Ͱ-ϿЀ-ӿ]")


def _hidden_style(style: str) -> bool:
    if any(p.search(style) for p in HIDDEN_STYLE) or _tiny_font(style):
        return True
    return bool(ZERO_BOX.search(style) and OVERFLOW_HIDDEN.search(style))


class _Reader(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, bool, bool, bool]] = []  # tag, hidden, skipped, tiny font
        self.visible: list[str] = []
        self.hidden: list[str] = []
        self.tiny: list[str] = []
        self.visible_urls: list[str] = []
        self.hidden_urls: list[str] = []
        self.blocks = 0
        self.comment_urls: list[str] = []

    def _state(self) -> tuple[bool, bool, bool]:
        hid = any(s[1] for s in self.stack)
        skip = any(s[2] for s in self.stack)
        tiny = any(s[3] for s in self.stack)
        return hid, skip, tiny

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        style = a.get("style", "")
        hidden = ("hidden" in a) or a.get("aria-hidden", "").lower() == "true" or _hidden_style(style) or (tag == "input" and a.get("type", "").lower() == "hidden")
        tiny = _tiny_font(style)
        parent_hidden, parent_skip, _ = self._state()
        if hidden and not parent_hidden and not parent_skip:
            self.blocks += 1
        href = a.get("href") or a.get("src") or ""
        if href.startswith(("http://", "https://")):
            (self.hidden_urls if (hidden or parent_hidden or parent_skip) else self.visible_urls).append(href)
        if tag in BLOCK:
            self._emit("\n")
        if tag in VOID:
            return
        self.stack.append((tag, hidden, tag in SKIP_TAGS, tiny))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break
        if tag in BLOCK:
            self._emit("\n")

    def handle_data(self, data):
        self._emit(data)

    def handle_comment(self, data):
        self.comment_urls += URL.findall(data)

    def _emit(self, s: str) -> None:
        hid, skip, tiny = self._state()
        if skip:
            self.hidden_urls += URL.findall(s)
            return
        if hid:
            self.hidden.append(s)
            if tiny:
                self.tiny.append(s)
            self.hidden_urls += URL.findall(s)
        else:
            self.visible.append(s)
            self.visible_urls += URL.findall(s)


def _strip_invisible(text: str) -> tuple[str, int, int]:
    flags = FLAG_TAGS.findall(text)
    work = FLAG_TAGS.sub("\x00FLAG\x00", text)
    tamper = sum(work.count(c) for c in BIDI_TAMPER)
    tamper += len(re.findall("(?<=\\w)[" + re.escape(ZERO_WIDTH) + "]+(?=\\w)", work))
    count = len(INVISIBLE.findall(work)) + len(TAG_CHARS.findall(work))
    work = INVISIBLE.sub("", work)
    work = TAG_CHARS.sub("", work)
    for f in flags:
        work = work.replace("\x00FLAG\x00", f, 1)
    return work, count, tamper


def _norm(text: str) -> str:
    text = text.replace("\xa0", " ")
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    return re.sub(r"\n{2,}", "\n", text).strip()


def instruction_lines(text: str) -> list[dict]:
    out = []
    for line in text.splitlines():
        s = line.strip()
        if not s:
            continue
        for pat, label in INSTRUCTION_PATTERNS:
            if pat.search(s):
                out.append({"label": label, "excerpt": s[:160]})
                break
    return out


def mixed_script_words(text: str) -> list[str]:
    words = re.findall(r"[^\W\d_]{2,}", text)
    return sorted({w for w in words if LATIN.search(w) and CYR_GREEK.search(w)})[:20]


def clean(d: dict) -> dict:
    raw_html = d.get("html")
    raw_text = d.get("text")
    if isinstance(raw_html, str) and raw_html:
        r = _Reader()
        try:
            r.feed(raw_html)
            r.close()
        except Exception:  # noqa: BLE001  a broken page still gets the invisible-character pass
            pass
        visible_raw = "".join(r.visible)
        hidden_raw = "\n".join(r.hidden)
        tiny_raw = "\n".join(r.tiny)
        blocks = r.blocks
        visible_urls, hidden_urls = set(r.visible_urls), set(r.hidden_urls + r.comment_urls)
    else:
        visible_raw, hidden_raw, tiny_raw, blocks = str(raw_text or ""), "", "", 0
        visible_urls, hidden_urls = set(URL.findall(visible_raw)), set()
    text, inv, tamper = _strip_invisible(visible_raw)
    hidden_text, inv_h, tamper_h = _strip_invisible(hidden_raw)
    text, hidden_text = _norm(text), _norm(hidden_text)
    vis_lines = instruction_lines(text)
    hid_lines = instruction_lines(hidden_text)
    mixed = mixed_script_words(text)
    only_hidden_urls = sorted(u for u in hidden_urls if u not in visible_urls)[:20]
    targeting = bool(vis_lines or hid_lines or tamper or tamper_h or mixed)
    findings = {
        "instruction_lines": [{"label": x["label"], "hidden": False, "excerpt": x["excerpt"]} for x in vis_lines]
                             + [{"label": x["label"], "hidden": True} for x in hid_lines],
        "invisible_chars": inv + inv_h,
        "tamper_chars": tamper + tamper_h,
        "hidden_blocks": blocks,
        "tiny_font_text": bool(_norm(tiny_raw)),
        "hidden_only_urls": only_hidden_urls,
        "mixed_script_words": mixed,
    }
    labels = sorted({x["label"] for x in findings["instruction_lines"]} | ({"tampering-characters"} if tamper or tamper_h else set())
                    | ({"mixed-script-words"} if mixed else set()))
    return {"verdict": "flagged" if targeting else "clean", "labels": labels, "text": text, "findings": findings}


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] != "clean":
        print(json.dumps({"ok": False, "reasons": ["usage: jobhunt_posting.py clean"]}))
        return 2
    try:
        d = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError as e:
        print(json.dumps({"ok": False, "reasons": [f"invalid JSON: {e}"]}))
        return 2
    print(json.dumps(clean(d), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
