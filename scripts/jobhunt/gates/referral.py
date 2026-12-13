"""referral gates: legal referral state changes, and sending an approved referral message.

One job that waits on a referral has a job record (`referrals/{id}`) and one record per person asked
(`referral_asks/{id}`). People are asked in waves (default 10 at a time). Each person gets one ask, at
most `max_followups` follow-ups (default 3, one every `followup_hours`, default 24), and, once someone
refers the user, a thank-you (the referrer) or a short "it's sorted, thank you" note (everyone else).

Job states:

    wanted -> asking -> given -> done
                     -> done (applied directly after the last follow-up, or the user said apply now)
                     -> closed (the posting closed) | skipped (the user dropped the job)

Every message is the user's: Claude only drafts it, the user approves it in the panel, and
`referral_send` lets exactly that text go to exactly that person, once per kind, within the daily caps
that keep a LinkedIn account safe.
"""
from __future__ import annotations

import re
from typing import Literal

from pydantic import Field

from ..common import Decision, Strict, deny

JobState = Literal["wanted", "asking", "given", "done", "closed", "skipped"]
TRANSITIONS: dict[str, set[str]] = {
    "wanted": {"asking", "done", "closed", "skipped"},
    "asking": {"given", "done", "closed", "skipped"},
    "given": {"done", "closed"},
    "done": set(),
    "closed": set(),
    "skipped": set(),
}
Kind = Literal["connect", "ask", "followup", "thanks", "sorted", "after_apply"]
Channel = Literal["email", "linkedin", "whatsapp", "phone", "other"]
MIN_FOLLOWUP_HOURS = 8
CONNECT_NOTE_MAX = 200  # LinkedIn's limit for a note on a connection request
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_LI = re.compile(r"linkedin\.com/in/([A-Za-z0-9_%-]+)", re.I)


def _addr(s: str) -> str:
    m = _EMAIL.search(s or "")
    return m.group(0).lower() if m else ""


def _li(s: str) -> str:
    m = _LI.search(s or "")
    return m.group(1).lower().rstrip("/") if m else ""


class ReferralInput(Strict):
    current: JobState
    new: JobState
    outcome: Literal["applied_via_referral", "applied_direct", "submitted_by_contact"] | None = Field(default=None, description="for done")
    given_by: str = Field(default="", description="for given: the person who referred the user")
    user_said: Literal["given", "submitted", "apply_now", "skip"] | None = Field(default=None, description="what the user pressed in the panel")
    live_verdict: Literal["open", "closed", "unclear"] | None = Field(default=None, description="closed-job check on the posting, for applied_direct and closed")
    followups_done: bool = Field(default=False, description="every person asked has had all follow-ups and the last interval has passed")
    all_declined: bool = Field(default=False, description="everyone asked said no and nobody is left to ask")
    close_risk: bool = Field(default=False, description="the posting is old enough that waiting longer risks it closing")
    asked_count: int = Field(default=0, ge=0, description="for asking: people whose ask was sent")


def referral_gate(i: ReferralInput) -> Decision:
    if i.new not in TRANSITIONS[i.current]:
        return deny(f"referral {i.current} -> {i.new} is not allowed")
    if i.new == "skipped" and i.user_said != "skip":
        return deny("only the user drops a job")
    if i.new == "asking" and i.asked_count < 1:
        return deny("asking needs at least one ask sent")
    if i.new == "given":
        if i.user_said != "given" or not i.given_by.strip():
            return deny("only the user says who referred them, in the panel")
    if i.new == "done":
        if i.outcome is None:
            return deny("done needs an outcome")
        if i.outcome == "submitted_by_contact" and i.user_said != "submitted":
            return deny("only the user can say a contact submitted the application")
        if i.outcome == "applied_via_referral" and i.current != "given":
            return deny("applying through the referral needs the referral to be given")
        if i.outcome == "applied_direct":
            if i.live_verdict is None:
                return deny("check the posting is still open before applying directly")
            if i.live_verdict == "closed":
                return deny("the posting is closed: move the referral to closed")
            if i.current == "asking" and not (i.followups_done or i.all_declined or i.close_risk or i.user_said == "apply_now"):
                return deny("people are still inside their follow-ups: apply directly after the last one, when the posting risks closing, or when the user says so")
    if i.new == "closed" and i.live_verdict != "closed" and i.user_said != "skip":
        return deny("closed needs the closed-job check to say closed, or the user to drop it")
    flags = ["live check unclear: applying anyway"] if i.new == "done" and i.live_verdict == "unclear" else []
    return Decision(allow=True, reasons=[f"referral {i.current} -> {i.new} allowed"], flags=flags)


class ReferralSendInput(Strict):
    kind: Kind
    channel: Channel
    draft_status: Literal["none", "proposed", "approved", "rejected", "sent", "cancelled"]
    approved_body: str
    send_body: str
    saved_address: str = Field(default="", description="the person's address saved by the user: an email address, or a linkedin.com/in/ profile link")
    to: str = Field(description="where this send goes: the email address, or the profile link the browser is on")
    cc: list[str] = Field(default_factory=list)
    sent_kinds: list[Kind] = Field(default_factory=list, description="kinds already sent to this person for this job, one entry per send")
    job_state: JobState
    is_referrer: bool = Field(default=False, description="this person gave the referral")
    hours_since_last: float | None = Field(default=None, ge=0, description="hours since the last message to this person")
    followup_hours: int = Field(default=24, ge=MIN_FOLLOWUP_HOURS)
    max_followups: int = Field(default=3, ge=0, le=5)
    connection: Literal["connected", "pending", "none", "unknown"] = Field(default="unknown", description="LinkedIn only: as the profile page shows it right now")
    sent_today: int = Field(default=0, ge=0, description="LinkedIn sends of this type (connect, or message) in the last 24 hours, across all jobs")
    daily_cap: int = Field(default=15, ge=0)


def referral_send_gate(i: ReferralSendInput) -> Decision:
    if i.channel not in ("email", "linkedin"):
        return deny(f"{i.channel} messages are sent by the user; Claude only drafts them")
    if i.draft_status != "approved":
        return deny(f"draft status is {i.draft_status}: only a draft the user approved may be sent")
    if not i.approved_body.strip() or i.send_body.strip() != i.approved_body.strip():
        return deny("text differs from what the user approved: re-propose the edited draft")
    if "—" in i.send_body or "–" in i.send_body:
        return deny("contains an em or en dash")
    if i.cc:
        return deny("no cc or extra recipients on referral messages")
    if i.channel == "email":
        if i.kind == "connect":
            return deny("a connection request is a LinkedIn step")
        if not _addr(i.saved_address) or _addr(i.to) != _addr(i.saved_address):
            return deny("a referral email goes only to the person's saved address")
    else:
        if not _li(i.saved_address) or _li(i.to) != _li(i.saved_address):
            return deny("a LinkedIn send goes only to the person's saved profile")
        if i.sent_today >= i.daily_cap:
            return deny(f"daily LinkedIn limit reached ({i.daily_cap}): the rest wait for tomorrow")
        if i.kind == "connect":
            if i.connection in ("connected", "pending"):
                return deny(f"already {i.connection}: no connection request")
            if len(i.send_body.strip()) > CONNECT_NOTE_MAX:
                return deny(f"a connection note is at most {CONNECT_NOTE_MAX} characters")
        elif i.connection != "connected":
            return deny("a LinkedIn message needs the person to be a connection: send the connection request first")
    once = {"connect", "ask", "thanks", "sorted", "after_apply"}
    if i.kind in once and i.kind in i.sent_kinds:
        return deny(f"a {i.kind} message was already sent to this person for this job")
    if i.kind == "followup":
        if "ask" not in i.sent_kinds:
            return deny("a follow-up comes after the ask")
        if i.sent_kinds.count("followup") >= i.max_followups:
            return deny(f"this person already had {i.max_followups} follow-ups")
        if i.hours_since_last is None or i.hours_since_last < i.followup_hours:
            return deny(f"a follow-up waits at least {i.followup_hours} hours after the last message")
    if i.kind in ("ask", "followup") and i.job_state not in ("wanted", "asking"):
        return deny(f"the job is {i.job_state}: no more asks or follow-ups")
    if i.kind == "thanks" and not (i.is_referrer and i.job_state in ("given", "done")):
        return deny("a thank-you goes to the person who referred the user, after the referral")
    if i.kind == "sorted":
        if i.is_referrer or i.job_state not in ("given", "done") or "ask" not in i.sent_kinds:
            return deny("the sorted note goes to the other people asked, after someone referred the user")
    if i.kind == "after_apply" and ("ask" not in i.sent_kinds or i.job_state != "done"):
        return deny("an after-apply note goes to someone asked, after the direct apply")
    if i.channel == "email":
        import sys
        from pathlib import Path

        sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
        import guardlib

        guardlib.ledger_allow(i.send_body)
    return Decision(allow=True, reasons=[f"approved {i.kind} to {i.channel} {i.to}"])
