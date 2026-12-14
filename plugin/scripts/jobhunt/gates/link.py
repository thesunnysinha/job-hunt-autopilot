"""link gate: is the page a job posting redirected to genuine, before anything is entered there.

The agent collects facts (redirect chain, what the page asks for, who runs the site); this gate turns them into a
verdict. A third-party recruiter or staffing firm is fine when its business is verified. A scam never is.
"""
from __future__ import annotations

import difflib
import ipaddress
import re
from typing import Literal
from urllib.parse import urlparse

from pydantic import Field

from ..common import Decision, Strict, deny
from .account import KNOWN_ATS, SHORTENERS

BAD_TLDS = (".xyz", ".top", ".click", ".work", ".icu", ".buzz", ".cfd", ".rest", ".monster", ".sbs", ".quest", ".cyou")
Verdict = Literal["genuine", "third_party", "suspicious", "scam", "unknown"]


class LinkInput(Strict):
    url: str = Field(description="final page the job redirects to, https")
    hops: list[str] = Field(default_factory=list, description="redirect chain in order, including the final url")
    company: str = Field(description="company named in the job posting")
    company_domain: str | None = Field(default=None, description="the company's real domain found by search, for example contoso.com")
    recruiter_verified: bool = Field(default=False, description="a third-party recruiter or staffing firm whose business was verified from independent public sources")
    recruiter_evidence: str = Field(default="", description="what proved it: registered business, own site with address, matching LinkedIn page")
    domain_age_days: int | None = Field(default=None, ge=0, description="age of the domain from public registration data, if found")
    asks_payment: bool = Field(default=False, description="asks for a fee, deposit, kit or training payment")
    asks_sensitive_id_early: bool = Field(default=False, description="asks for Aadhaar, PAN, passport, bank or card details before any interview")
    contact_via_messenger: bool = Field(default=False, description="moves the conversation to WhatsApp, Telegram or similar")
    free_email_contact: bool = Field(default=False, description="recruiter writes from a free mail address while claiming to be the company")


def _host(u: str) -> str:
    return (urlparse(u).hostname or "").lower()


def _suffix(host: str, d: str) -> bool:
    d = d.lower().lstrip(".")
    return bool(d) and (host == d or host.endswith("." + d))


def _label(host: str) -> str:
    parts = host.split(".")
    return parts[-2] if len(parts) >= 2 else host


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def link_verdict(i: LinkInput) -> tuple[Verdict, list[str]]:
    u = urlparse(i.url)
    host = _host(i.url)
    why: list[str] = []
    scam: list[str] = []
    if i.asks_payment:
        scam.append("asks for a payment: genuine employers never charge candidates")
    if i.asks_sensitive_id_early:
        scam.append("asks for ID or bank details before any interview")
    if i.contact_via_messenger and i.free_email_contact:
        scam.append("claims to be the company but uses a free mail address and moves to a messenger")
    if scam:
        return "scam", scam

    if u.scheme != "https" or not host:
        why.append("not an https page")
    try:
        ipaddress.ip_address(host)
        why.append("bare IP address")
    except ValueError:
        pass
    if any(_suffix(host, s) for s in SHORTENERS):
        why.append("shortened link")
    if host.startswith("xn--") or ".xn--" in host:
        why.append("look-alike characters in the domain")
    if host.endswith(BAD_TLDS):
        why.append("domain ending often used by throwaway sites")
    if i.domain_age_days is not None and i.domain_age_days < 180:
        why.append(f"domain is only {i.domain_age_days} days old")
    if i.free_email_contact:
        why.append("recruiter uses a free mail address")
    if i.contact_via_messenger:
        why.append("moves the conversation to a messenger")
    if len(i.hops) > 5:
        why.append(f"{len(i.hops)} redirects")

    ats = any(_suffix(host, a) for a in KNOWN_ATS)
    own = bool(i.company_domain) and _suffix(host, i.company_domain or "")
    if not own and not ats:
        label, cslug = _label(host), _slug(i.company)
        cdom = _label(i.company_domain.lower()) if i.company_domain else ""
        near = any(c and (difflib.SequenceMatcher(None, label, c).ratio() >= 0.8 or (len(c) >= 4 and c in label.replace("-", "")))
                   for c in (cslug, cdom))
        if near and not i.recruiter_verified:
            why.append("domain imitates the company name but is not the company's domain")
    if why:
        return "suspicious", why

    if own or ats:
        return "genuine", ["company's own domain" if own else "known applicant tracking system"]
    if i.recruiter_verified and i.recruiter_evidence.strip():
        if i.domain_age_days is None or i.domain_age_days < 365:
            return "unknown", ["third-party recruiter claimed but domain age is not confirmed as a year or more"]
        return "third_party", [f"verified recruiter: {i.recruiter_evidence.strip()}"]
    return "unknown", ["not the company's domain, not a known ATS, and no verified recruiter evidence"]


def link_gate(i: LinkInput) -> Decision:
    verdict, why = link_verdict(i)
    flags = [f"verdict:{verdict}"]
    if verdict in ("genuine", "third_party"):
        return Decision(allow=True, reasons=why, flags=flags)
    d = deny(*why)
    d.flags = flags
    return d
