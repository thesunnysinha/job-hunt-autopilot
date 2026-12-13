"""referral gates: legal referral state changes, and sending an approved referral message.

A referral record (`referrals/{id}` in the panel) moves through:

    wanted -> asked -> nudged -> replied -> given | declined | no_reply -> done | closed
                                                                       skipped (user)

`done` means the job was applied to (through the referral, directly, or the contact submitted it);
`closed` means the posting closed or the user dropped it. Every message to a contact is the user's:
Claude only drafts it, the user approves it in the panel, and `referral_send` lets exactly that text
go to exactly the contact's saved address, once per kind.
"""
from __future__ import annotations

import re
from typing import Literal

from pydantic import Field

from ..common import Decision, Strict, deny

State = Literal["wanted", "asked", "nudged", "replied", "given", "declined", "no_reply", "done", "closed", "skipped"]
TRANSITIONS: dict[str, set[str]] = {
    "wanted": {"asked", "done", "closed", "skipped"},
    "asked": {"nudged", "replied", "given", "declined", "no_reply", "done", "closed", "skipped"},
    "nudged": {"replied", "given", "declined", "no_reply", "done", "closed", "skipped"},
    "replied": {"given", "declined", "done", "closed", "skipped"},
    "given": {"done", "closed"},
    "declined": {"done", "closed"},
    "no_reply": {"done", "closed"},
    "done": set(),
    "closed": set(),
    "skipped": set(),
}
MIN_NUDGE_DAYS = 2
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def _addr(s: str) -> str:
    m = _EMAIL.search(s or "")
    return m.group(0).lower() if m else ""


class ReferralInput(Strict):
    current: State
    new: State
    contact_name: str = Field(default="", description="the person asked for the referral")
    channel: Literal["email", "linkedin", "whatsapp", "phone", "other"] | None = None
    sent_by: Literal["gmail", "user"] | None = Field(default=None, description="for asked and nudged: who sent the message; gmail only after referral_send allowed it")
    days_since_ask: float | None = Field(default=None, ge=0)
    nudge_days: int = Field(default=3, ge=MIN_NUDGE_DAYS)
    wait_days: int = Field(default=5, ge=1)
    outcome_source: Literal["user", "mail"] | None = Field(default=None, description="for given, declined, replied: the user said so in the panel, or mail came from the contact")
    mail_from: str = Field(default="", description="sender of that mail, when outcome_source is mail")
    contact_address: str = ""
    outcome: Literal["applied_via_referral", "applied_direct", "submitted_by_contact"] | None = Field(default=None, description="for done")
    live_verdict: Literal["open", "closed", "unclear"] | None = Field(default=None, description="closed-job check on the posting, for applied_direct and closed")
    close_risk: bool = Field(default=False, description="the posting is old enough that waiting longer risks it closing")
    user_said: Literal["apply_now", "skip", "given", "declined", "submitted", "sent_myself"] | None = None


def referral_gate(i: ReferralInput) -> Decision:
    if i.new not in TRANSITIONS[i.current]:
        return deny(f"referral {i.current} -> {i.new} is not allowed")
    if i.new == "skipped" and i.user_said != "skip":
        return deny("only the user skips a referral")
    if i.new in {"asked", "nudged"}:
        if not i.contact_name or not i.channel:
            return deny("a referral ask needs the contact's name and channel")
        if i.sent_by is None:
            return deny(f"{i.new} needs who sent the message: gmail after an approved draft, or the user")
        if i.sent_by == "user" and i.user_said != "sent_myself":
            return deny("only the user can say they sent the message themselves")
    if i.new == "nudged":
        if i.days_since_ask is None or i.days_since_ask < i.nudge_days:
            return deny(f"a follow-up to the contact waits at least {i.nudge_days} days after the ask")
    if i.new == "no_reply":
        if i.days_since_ask is None or i.days_since_ask < i.wait_days:
            return deny(f"no_reply needs {i.wait_days} days since the ask")
    if i.new in {"given", "declined", "replied"}:
        if i.outcome_source is None:
            return deny(f"{i.new} needs a source: the user in the panel or mail from the contact")
        if i.outcome_source == "user" and i.new != "replied" and i.user_said != i.new:
            return deny(f"the user has not said {i.new}")
        if i.outcome_source == "mail":
            if not _addr(i.mail_from) or _addr(i.mail_from) != _addr(i.contact_address):
                return deny("that mail is not from the contact's saved address")
            if i.new != "replied":
                return deny("mail alone moves a referral to replied; the user confirms given or declined")
    if i.new == "done":
        if i.outcome is None:
            return deny("done needs an outcome")
        if i.outcome == "submitted_by_contact" and i.user_said != "submitted":
            return deny("only the user can say the contact submitted the application")
        if i.outcome == "applied_via_referral" and i.current != "given":
            return deny("applying through the referral needs the referral to be given")
        if i.outcome == "applied_direct":
            if i.live_verdict is None:
                return deny("check the posting is still open before applying directly")
            if i.live_verdict == "closed":
                return deny("the posting is closed: move the referral to closed")
            waited = i.days_since_ask is not None and i.days_since_ask >= i.wait_days
            if i.current in {"asked", "nudged", "replied"} and not (waited or i.close_risk or i.user_said == "apply_now"):
                return deny(f"still inside the {i.wait_days}-day referral wait: apply directly after it, when the posting risks closing, or when the user says so")
    if i.new == "closed" and i.live_verdict != "closed" and i.user_said != "skip":
        return deny("closed needs the closed-job check to say closed, or the user to drop it")
    flags = ["live check unclear: applying anyway"] if i.new == "done" and i.live_verdict == "unclear" else []
    return Decision(allow=True, reasons=[f"referral {i.current} -> {i.new} allowed"], flags=flags)


class ReferralSendInput(Strict):
    kind: Literal["ask", "nudge", "after_apply"]
    channel: Literal["email", "linkedin", "whatsapp", "phone", "other"]
    draft_status: Literal["none", "proposed", "approved", "rejected", "sent"]
    approved_body: str
    send_body: str
    contact_address: str = Field(description="the contact's address saved by the user on the contact record")
    to: str
    cc: list[str] = Field(default_factory=list)
    already_sent: list[Literal["ask", "nudge", "after_apply"]] = Field(default_factory=list, description="kinds already sent to this contact for this job")
    days_since_ask: float | None = Field(default=None, ge=0)
    nudge_days: int = Field(default=3, ge=MIN_NUDGE_DAYS)


def referral_send_gate(i: ReferralSendInput) -> Decision:
    if i.channel != "email":
        return deny(f"{i.channel} messages are sent by the user; Claude only drafts them")
    if i.draft_status != "approved":
        return deny(f"draft status is {i.draft_status}: only a draft the user approved may be sent")
    if not i.approved_body.strip() or i.send_body.strip() != i.approved_body.strip():
        return deny("text differs from what the user approved: re-propose the edited draft")
    if not _addr(i.contact_address) or _addr(i.to) != _addr(i.contact_address):
        return deny("a referral message goes only to the contact's saved address")
    if i.cc:
        return deny("no cc or extra recipients on referral messages")
    if i.kind in i.already_sent:
        return deny(f"a {i.kind} message was already sent to this contact for this job")
    if i.kind == "nudge":
        if "ask" not in i.already_sent:
            return deny("a follow-up comes after the ask")
        if i.days_since_ask is None or i.days_since_ask < i.nudge_days:
            return deny(f"a follow-up waits at least {i.nudge_days} days after the ask")
    if "—" in i.send_body or "–" in i.send_body:
        return deny("contains an em or en dash")
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    import guardlib

    guardlib.ledger_allow(i.send_body)
    return Decision(allow=True, reasons=[f"approved {i.kind} to the contact's saved address"])
