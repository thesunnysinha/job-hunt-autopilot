#!/usr/bin/env python3
"""What's new after an update. Stdlib only, for Claude Code and Codex.

  jobhunt_whatsnew.py --from <version|none> [--to <version>] [--limit N] [--root <plugin folder>]

Reads the plugin's CHANGELOG.md and prints, as JSON, the released sections newer than --from up to the
installed version (--to, default: the plugin manifest), newest first. Each entry is cut to its first
sentence so the user hears a few plain lines. With no earlier version only the installed release is shown.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAX_CHARS = 160
LIMIT = 12
SECTION = re.compile(r"^## \[([^\]]+)\](?:[ \t]*-[ \t]*(\S+))?", re.M)


def vt(v: str) -> tuple[int, ...]:
    """0.42.1, v0.42.1, 0.42.1-rc1 and 0.42 all parse; padded so 0.42 equals 0.42.0. Empty when unreadable."""
    m = re.fullmatch(r"v?(\d+(?:\.\d+)*)(?:[-+].*)?", (v or "").strip())
    if not m:
        return ()
    parts = [int(x) for x in m.group(1).split(".")]
    return tuple(parts + [0] * (3 - len(parts)))


ABBREV = re.compile(r"\b(?:e\.g|i\.e|vs|etc|incl|approx|Mr|Ms|Dr)\.$", re.I)


def first_sentence(text: str) -> str:
    text = " ".join(text.split())
    for m in re.finditer(r"[.!?](?=\s+[A-Z(`\"]|$)", text):
        if not ABBREV.search(text[: m.end()]) and text[: m.end()].count("`") % 2 == 0:
            text = text[: m.end()]
            break
    if len(text) > MAX_CHARS:
        text = text[: MAX_CHARS - 3].rsplit(" ", 1)[0].rstrip(",;:")
        if text.count("`") % 2:
            text = text[: text.rindex("`")].rstrip()
        text += "..."
    return text


def entries(body: str) -> list[dict]:
    """Top-level bullets under their ### heading; a bullet's wrapped lines join it."""
    out: list[dict] = []
    kind = ""
    for line in body.splitlines():
        if line.startswith("### "):
            kind = line[4:].strip()
        elif line.startswith("- "):
            out.append({"kind": kind, "text": line[2:]})
        elif out and line.startswith((" ", "\t")) and line.strip():
            out[-1]["text"] += " " + line.strip()
    return [{"kind": e["kind"], "text": first_sentence(e["text"])} for e in out]


def whatsnew(log: str, frm: str | None, to: str, limit: int = LIMIT) -> dict:
    heads = list(SECTION.finditer(log))
    top, low = vt(to or ""), vt(frm or "")
    releases, shown, more = [], 0, 0
    for i, m in enumerate(heads):
        ver = m.group(1)
        v = vt(ver)
        if not v or not top or v > top:
            continue
        if low:
            if v <= low:
                continue
        elif v != top:
            continue
        end = heads[i + 1].start() if i + 1 < len(heads) else len(log)
        items = entries(log[m.end():end])
        keep = items[: max(limit - shown, 0)]
        more += len(items) - len(keep)
        shown += len(keep)
        if keep:
            releases.append({"version": ver, "date": m.group(2) or "", "items": keep})
    out = {"from": frm or "none", "to": to, "releases": releases, "more": more}
    if frm and frm != "none" and not low:
        out["fromUnreadable"] = True  # shown like a new install; the caller should say so, not claim nothing else changed
    return out


def installed_version(root: Path) -> str:
    for manifest in (".claude-plugin/plugin.json", ".codex-plugin/plugin.json"):
        try:
            return json.loads((root / manifest).read_text())["version"]
        except (OSError, ValueError, KeyError):
            continue
    return ""


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="frm", default="none")
    ap.add_argument("--to", default="")
    ap.add_argument("--limit", type=int, default=LIMIT)
    ap.add_argument("--root", default=str(ROOT))
    a = ap.parse_args(argv)
    root = Path(a.root)
    try:
        log = (root / "CHANGELOG.md").read_text()
    except OSError:
        log = ""
    print(json.dumps(whatsnew(log, a.frm, a.to or installed_version(root), a.limit), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
