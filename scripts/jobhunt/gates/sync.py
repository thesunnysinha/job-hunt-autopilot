"""sync gate: a platform's sync report may only claim what Claude actually saw and must name what the user has to do."""
from __future__ import annotations

from typing import Literal

from pydantic import Field

from ..common import Decision, Strict, deny

AUTO_FIX_FIELDS = ("headline", "summary", "skills", "preferences")
ITEMS = ("login", "resume", "headline", "summary", "skills", "experience", "preferences", "contact")


class SyncItem(Strict):
    key: Literal["login", "resume", "headline", "summary", "skills", "experience", "preferences", "contact"]
    state: Literal["synced", "fixed", "stale", "manual", "unknown", "na"] = Field(description="synced=matches the base profile, fixed=Claude updated it this run and read it back, stale=differs and Claude may fix it, manual=only the user can do it, unknown=could not read, na=site has no such field")
    evidence: str = Field(default="", description="what was seen on the site, for example 'resume file on site: Sample_Person_2026.pdf, dated 2026-11-30'")
    note: str = Field(default="", description="for fixed, stale or manual: what changed (fixed), what differs (stale) or what the user must do (manual)")
    why_manual: str = Field(default="", description="for manual: why Claude could not do it itself, for example the site needs a file upload the browser cannot make, a password, a CAPTCHA or an identity check")


class SyncInput(Strict):
    platform: str
    items: list[SyncItem] = Field(min_length=1)
    auto_fix_profiles: bool = Field(default=False, description="profile autoFixProfiles: Claude updates out-of-date fields itself, so stale may not be left behind and manual needs a reason")


def sync_gate(i: SyncInput) -> Decision:
    errs: list[str] = []
    seen: set[str] = set()
    for it in i.items:
        if it.key in seen:
            errs.append(f"{it.key} listed twice")
        seen.add(it.key)
        if it.state == "synced" and not it.evidence.strip():
            errs.append(f"{it.key}: synced needs evidence of what was seen on the site")
        if it.state == "fixed" and (not it.evidence.strip() or not it.note.strip()):
            errs.append(f"{it.key}: fixed needs evidence from reading it back after the change and a note of what changed")
        if i.auto_fix_profiles and it.state == "stale":
            errs.append(f"{it.key}: stale is not allowed with auto fix on: fix it and mark fixed, or mark manual with why_manual")
        if i.auto_fix_profiles and it.state == "manual" and it.key in AUTO_FIX_FIELDS and not it.why_manual.strip():
            errs.append(f"{it.key}: Claude can edit this field, so manual needs why_manual saying what stopped it")
        if it.state in ("stale", "manual") and not it.note.strip():
            errs.append(f"{it.key}: {it.state} needs a note saying what differs or what the user must do")
        if any(c in (it.evidence + it.note + it.why_manual) for c in "—–"):
            errs.append(f"{it.key}: contains an em or en dash")
    missing = [k for k in ITEMS if k not in seen]
    if missing:
        errs.append("not reported: " + ", ".join(missing) + " (use unknown or na)")
    return deny(*errs) if errs else Decision(allow=True, reasons=["every item has evidence or a named action"])
