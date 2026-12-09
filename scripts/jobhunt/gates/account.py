"""account gate: may Claude open and pre-fill a sign-up form on this site, and with what.

Claude never types passwords or codes and never decides to create an account by itself, so the gate
checks the site, the fields it intends to fill, and that the user approved this account in chat.
"""
from __future__ import annotations

import ipaddress
from urllib.parse import urlparse

from pydantic import Field

from ..common import Decision, Strict, deny

# Hosts of common applicant tracking systems that hold a candidate account for many companies.
KNOWN_ATS = (
    "myworkdayjobs.com", "myworkdaysite.com", "greenhouse.io", "lever.co", "ashbyhq.com", "smartrecruiters.com",
    "icims.com", "taleo.net", "oraclecloud.com", "successfactors.com", "successfactors.eu", "jobvite.com",
    "workable.com", "recruitee.com", "breezy.hr", "keka.com", "darwinbox.in", "darwinbox.com", "freshteam.com",
    "bamboohr.com", "zohorecruit.com", "teamtailor.com", "pinpointhq.com",
)
SHORTENERS = ("bit.ly", "t.co", "tinyurl.com", "goo.gl", "ow.ly", "lnkd.in", "is.gd", "rb.gy", "cutt.ly")
ALLOWED_FIELDS = {
    "first_name", "last_name", "full_name", "email", "phone", "country", "city", "linkedin_url",
    "current_company", "current_title", "experience_years",
}
SECRET_FIELDS = {"password", "confirm_password", "new_password", "otp", "code", "verification_code", "pin", "security_answer"}
SENSITIVE_FIELDS = {"ssn", "aadhaar", "pan", "passport", "dob", "date_of_birth", "gender", "caste", "religion", "bank_account", "card_number", "cvv"}
QUERY_SECRET_KEYS = ("password", "passwd", "token", "otp", "code", "session")


class AccountInput(Strict):
    url: str = Field(description="exact sign-up page address, https")
    company_domain: str | None = Field(default=None, description="the company's own domain, for example contoso.com")
    existing_domains: list[str] = Field(default_factory=list, description="domains that already have an account in the panel")
    avoid_hosts: list[str] = Field(default_factory=list, description="hosts the user never wants to use, for example an avoided ATS")
    validated_hosts: list[str] = Field(default_factory=list, description="hosts the link gate judged genuine or a verified third-party recruiter")
    fields: list[str] = Field(default_factory=list, description="names of the form fields Claude intends to fill")
    user_approved: bool = Field(default=False, description="the user approved creating this account in chat this session")
    wants_terms: bool = Field(default=False, description="the form needs a terms or privacy box ticked")
    terms_approved: bool = Field(default=False, description="the user approved accepting those terms in chat")
    marketing_opt_in: bool = Field(default=False, description="a marketing or newsletter box would be ticked")


def _suffix(host: str, domain: str) -> bool:
    d = domain.lower().lstrip(".")
    return bool(d) and (host == d or host.endswith("." + d))


def account_gate(i: AccountInput) -> Decision:
    reasons: list[str] = []
    u = urlparse(i.url)
    host = (u.hostname or "").lower()

    if u.scheme != "https" or not host:
        return deny("sign-up address must be an https link")
    if u.username or u.password is not None:
        reasons.append("address carries credentials")
    try:
        ipaddress.ip_address(host)
        reasons.append("address is a bare IP, not a company site")
    except ValueError:
        pass
    if any(_suffix(host, s) for s in SHORTENERS):
        reasons.append("shortened link: open the real company page instead")
    if any(k + "=" in (u.query or "").lower() for k in QUERY_SECRET_KEYS):
        reasons.append("address carries a secret in its query string")
    if any(_suffix(host, a) for a in i.avoid_hosts):
        reasons.append(f"{host} is on the user's avoid list")

    own = bool(i.company_domain) and _suffix(host, i.company_domain or "")
    if not own and not any(_suffix(host, a) for a in KNOWN_ATS) and not any(_suffix(host, v) for v in i.validated_hosts):
        reasons.append("host is neither the company's own domain, a known applicant tracking system, nor validated by the link gate")

    if any(_suffix(host, d) for d in i.existing_domains):
        return deny("an account already exists for this site: hand off a sign-in instead of creating another")

    names = {f.strip().lower() for f in i.fields}
    secret = sorted(names & SECRET_FIELDS)
    if secret:
        reasons.append(f"{', '.join(secret)} are the user's to type: hand off, never fill")
    other = sorted(names - ALLOWED_FIELDS - SECRET_FIELDS)
    if other:
        reasons.append(f"fields not allowed to be pre-filled: {', '.join(other)}" + (" (sensitive)" if set(other) & SENSITIVE_FIELDS else ""))
    if i.marketing_opt_in:
        reasons.append("marketing opt-ins stay unticked")
    if i.wants_terms and not i.terms_approved:
        reasons.append("terms need the user's approval in chat")
    if not i.user_approved:
        reasons.append("create_account needs explicit approval in chat for this site")

    if reasons:
        return deny(*reasons)
    return Decision(allow=True, reasons=["own site or known ATS, approved, only profile fields"],
                    flags=["stop_before_password", "hand_off_verification"])
