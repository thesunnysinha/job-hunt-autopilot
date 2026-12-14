"""reply gate: an email may be sent only if the user approved exactly this text to exactly this sender."""
from __future__ import annotations

import re
from typing import Literal

from pydantic import Field

from ..common import Decision, Strict, deny

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


class ReplyInput(Strict):
    draft_status: Literal["none", "proposed", "approved", "rejected", "sent"] = Field(description="panel draftStatus of the inbox item")
    approved_body: str = Field(description="draft text as stored in the panel when the user pressed Approve")
    send_body: str = Field(description="text about to be sent")
    thread_sender: str = Field(description="address that wrote the original message")
    to: str = Field(description="address the reply goes to")
    cc: list[str] = Field(default_factory=list)
    attachments: list[str] = Field(default_factory=list, description="Drive file ids of files to attach; only the user's resume is allowed")
    resume_file_id: str = Field(default="", description="Drive file id of the resume the approved text links to or says is attached")
    attach_resume: bool = Field(default=False, description="the approved draft says the resume is attached (inbox attachResume)")


def _addr(s: str) -> str:
    m = _EMAIL.search(s or "")
    return m.group(0).lower() if m else ""


def reply_gate(i: ReplyInput) -> Decision:
    if i.draft_status != "approved":
        return deny(f"draft status is {i.draft_status}: only an approved draft may be sent")
    if not i.approved_body.strip() or i.send_body.strip() != i.approved_body.strip():
        return deny("text differs from what the user approved: re-propose the edited draft")
    if not _addr(i.thread_sender) or _addr(i.to) != _addr(i.thread_sender):
        return deny("reply may only go to the sender of the original message")
    if i.cc:
        return deny("no cc or extra recipients on automated replies")
    if i.attachments:
        rid = i.resume_file_id.strip()
        if not rid:
            return deny("an attachment needs the resume file id the approved draft refers to")
        if any(a.strip() != rid for a in i.attachments) or len(i.attachments) > 1:
            return deny("only the one resume file the approved draft refers to may be attached")
        if rid not in i.approved_body and not i.attach_resume:
            return deny("the approved text neither links this resume nor says it is attached")
    if "—" in i.send_body or "–" in i.send_body:
        return deny("contains an em or en dash")
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    import guardlib

    guardlib.ledger_allow(i.send_body, files=len(i.attachments))  # lets the PreToolUse hook pass exactly this text, once, for 15 minutes
    return Decision(allow=True, reasons=["approved text, original sender only" + (", resume attached" if i.attachments else "")])
