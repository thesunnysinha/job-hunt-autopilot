"""sync gate: a platform's sync report may only claim what Claude actually saw and must name what the user has to do."""
from __future__ import annotations

from typing import Literal

from pydantic import Field

from ..common import Decision, Strict, deny

ITEMS = ("login", "resume", "headline", "summary", "skills", "experience", "preferences", "contact")


class SyncItem(Strict):
    key: Literal["login", "resume", "headline", "summary", "skills", "experience", "preferences", "contact"]
    state: Literal["synced", "stale", "manual", "unknown", "na"] = Field(description="synced=matches the base profile, stale=differs and Claude may fix it, manual=only the user can do it, unknown=could not read, na=site has no such field")
    evidence: str = Field(default="", description="what was seen on the site, for example 'resume file on site: Sunny_Sinha_2026.pdf, dated 2026-11-30'")
    note: str = Field(default="", description="for stale or manual: exactly what is different or what the user must do")


class SyncInput(Strict):
    platform: str
    items: list[SyncItem] = Field(min_length=1)


def sync_gate(i: SyncInput) -> Decision:
    errs: list[str] = []
    seen: set[str] = set()
    for it in i.items:
        if it.key in seen:
            errs.append(f"{it.key} listed twice")
        seen.add(it.key)
        if it.state == "synced" and not it.evidence.strip():
            errs.append(f"{it.key}: synced needs evidence of what was seen on the site")
        if it.state in ("stale", "manual") and not it.note.strip():
            errs.append(f"{it.key}: {it.state} needs a note saying what differs or what the user must do")
        if any(c in (it.evidence + it.note) for c in "—–"):
            errs.append(f"{it.key}: contains an em or en dash")
    missing = [k for k in ITEMS if k not in seen]
    if missing:
        errs.append("not reported: " + ", ".join(missing) + " (use unknown or na)")
    return deny(*errs) if errs else Decision(allow=True, reasons=["every item has evidence or a named action"])
