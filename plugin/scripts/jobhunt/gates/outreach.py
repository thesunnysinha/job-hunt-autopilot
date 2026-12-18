"""outreach_send gate: sending one approved message to a recruiter found through a LinkedIn hiring post.

Each recruiter has one record (`outreach/{id}`), so a person is contacted once: a connection request with a
short note (and one message after they accept), or a single message when already connected, or a single
email when the post or the recruiter's own profile gives an address. Claude only drafts; the user approves
each draft in the panel, and this gate lets exactly that text go to exactly that person, within the same
daily LinkedIn caps the referral messages use.
"""
from __future__ import annotations

import re
from typing import Literal
from urllib.parse import unquote, urlsplit

from pydantic import Field

from ..common import Decision, Strict, deny
from .referral import CONNECT_NOTE_MAX, _addr

NO_REPLY = re.compile(r"(^|[-_.+])(no[-_.]?reply|do[-_.]?not[-_.]?reply)([-_.+@]|$)|^(mailer-daemon|notifications?)\b", re.I)


def profile_slug(url: str) -> str:
    """The person's slug when `url` is an https linkedin.com/in/ profile page, else "" (same rule as jobhunt_outreach)."""
    p = urlsplit(str(url or "").strip())
    host = (p.hostname or "").lower()
    if p.scheme != "https" or p.username or p.password or not (host == "linkedin.com" or host.endswith(".linkedin.com")):
        return ""
    parts = [x for x in p.path.split("/") if x]
    if len(parts) < 2 or parts[0].lower() != "in":
        return ""
    return unquote(parts[1]).lower()

Kind = Literal["connect", "message", "email"]


class OutreachSendInput(Strict):
    kind: Kind
    draft_status: Literal["none", "proposed", "approved", "rejected", "sent", "cancelled"]
    approved_body: str
    approved_kind: Kind | Literal[""] = Field(description="the outreach doc's approvedKind: the kind the user approved (only the panel writes it)")
    approved_to: str = Field(description="the outreach doc's approvedTo: the address or profile link the user approved it for (only the panel writes it)")
    send_body: str
    to: str = Field(description="where this send goes: the email address, or the profile link the browser is on")
    cc: list[str] = Field(default_factory=list)
    saved_profile: str = Field(default="", description="the recruiter's linkedin.com/in/ link saved on the record")
    saved_address: str = Field(default="", description="email only: the address saved on the record")
    address_source: Literal["post", "profile", ""] = Field(default="", description="email only: where the address was read")
    source_text: str = Field(default="", description="email only: the post text, or the profile's contact info, the address was read from")
    sent_kinds: list[Kind] = Field(description="kinds already sent to this person, one entry per send (an empty list when none)")
    already_contacted: bool = Field(description="the user wrote to this person before, outside this record")
    mailbox_used: bool = Field(default=True, description="email only: another outreach record already sent to this address (false only when none has)")
    connection: Literal["connected", "pending", "none", "unknown"] = Field(default="unknown", description="as the profile shows it right now")
    sent_today: int = Field(ge=0, description="sends of this type in the last 24 hours (LinkedIn connects, LinkedIn messages, or outreach emails), counting referral messages too")
    daily_cap: int = Field(ge=0, description="linkedinConnectsPerDay, linkedinMessagesPerDay or outreachEmailsPerDay")


def outreach_send_gate(i: OutreachSendInput) -> Decision:
    if i.draft_status != "approved":
        return deny(f"draft status is {i.draft_status}: only a draft the user approved may be sent")
    if not i.approved_body.strip() or i.send_body.strip() != i.approved_body.strip():
        return deny("text differs from what the user approved: re-propose the edited draft")
    if i.approved_kind != i.kind:
        return deny(f"the user approved a {i.approved_kind or 'different'} draft, not a {i.kind}: re-propose it")
    if (_addr(i.approved_to) != _addr(i.to) or not _addr(i.to)) if i.kind == "email" else (not profile_slug(i.approved_to) or profile_slug(i.approved_to) != profile_slug(i.to)):
        return deny("the user approved this text for someone else: re-propose it")
    if "—" in i.send_body or "–" in i.send_body:
        return deny("contains an em or en dash")
    if i.cc:
        return deny("no cc or extra recipients on outreach messages")
    if i.already_contacted:
        return deny("the user already wrote to this person: no cold outreach on top")
    if i.sent_today >= i.daily_cap:
        return deny(f"daily limit reached ({i.daily_cap}): the rest wait for tomorrow")
    if i.kind == "email":
        addr = _addr(i.saved_address)
        if not addr or _addr(i.to) != addr or i.to.strip().lower() != addr:
            return deny("an outreach email goes only to the address saved on the record")
        if i.address_source not in ("post", "profile"):
            return deny("an outreach email needs an address the post or the recruiter's profile gives; never a guessed one")
        if addr not in {m.lower() for m in re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", i.source_text)}:
            return deny(f"the address does not appear in the {i.address_source or 'post'} text: never a guessed one")
        if i.mailbox_used:
            return deny("outreach already wrote to this address: one mail per mailbox")
        if NO_REPLY.search(addr.split("@")[0]):
            return deny("a no-reply address is not a way to reach a recruiter")
        if i.sent_kinds:
            return deny("this person was already contacted")
        if i.connection == "pending":
            return deny("a connection request to this person is already pending: no email on top")
    else:
        if not profile_slug(i.saved_profile) or profile_slug(i.to) != profile_slug(i.saved_profile):
            return deny("a LinkedIn send goes only to the recruiter's saved profile")
        if "email" in i.sent_kinds:
            return deny("this person was already emailed")
        if i.kind == "connect":
            if i.sent_kinds:
                return deny("this person was already contacted")
            if i.connection != "none":
                # unknown may hide a pending request: only a profile read as not connected gets one
                return deny(f"connection is {i.connection}: a request goes only when the profile shows Connect")
            if len(i.send_body.strip()) > CONNECT_NOTE_MAX:
                return deny(f"a connection note is at most {CONNECT_NOTE_MAX} characters")
        else:
            if i.connection != "connected":
                return deny("a LinkedIn message needs the person to be a connection: send the connection request first")
            if "message" in i.sent_kinds:
                return deny("this person already had a message")
    if i.kind == "email":
        import sys
        from pathlib import Path

        sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
        import guardlib

        guardlib.ledger_allow(i.send_body)  # no attachment: an outreach email links the resume instead
    return Decision(allow=True, reasons=[f"approved {i.kind} to {i.to}"])
