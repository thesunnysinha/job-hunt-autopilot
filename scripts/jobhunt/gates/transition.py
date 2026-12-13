"""transition gate: legal application status changes."""
from __future__ import annotations

from typing import Literal
from urllib.parse import urlparse

from pydantic import Field

from ..common import Decision, Strict, deny


Status = Literal["applied", "blocked", "failed", "skipped", "resolved", "to_submit", "expired"]
TRANSITIONS: dict[str, set[str]] = {
    "new": {"applied", "blocked", "failed", "skipped", "to_submit"},
    "blocked": {"resolved", "applied", "failed", "to_submit", "expired"},
    "failed": {"resolved", "applied", "expired"},
    "skipped": {"applied"},
    "applied": set(),
    "resolved": {"applied"},
    "to_submit": {"applied", "expired"},
    "expired": {"applied", "blocked"},
}


BLOCKER_KINDS = {"captcha", "login", "signup", "password", "otp", "upload", "form", "external", "answer", "unconfirmed", "other"}
VAGUE = {"needs login", "login required", "blocked", "failed", "error", "needs sign up", "needs signup", "needs user", "company site needs login"}
# Blocks that mean "the job lives on a company or other site": under quick apply only these are skipped, not blocked.
OFF_PLATFORM = {"signup", "login", "external", "form"}


class TransitionInput(Strict):
    current: Literal["new", "applied", "blocked", "failed", "skipped", "resolved", "to_submit", "expired"]
    new: Status
    reason: str = ""
    company: str = Field(default="", description="company name, required for blocked and failed")
    role: str = Field(default="", description="job title, required for blocked and failed")
    kind: str = Field(default="", description="blocker kind: captcha, login, signup, password, otp, upload, form, external, answer (waits on the user's answer), unconfirmed (submitted, not yet shown by the platform), other")
    url: str = Field(default="", description="exact https page where it stopped, required for blocked and failed")
    next_step: str = Field(default="", description="the one concrete thing that unblocks it, and who does it")
    quick_apply_only: bool = Field(default=False, description="profile quickApplyOnly")
    user_queued: bool = Field(default=False, description="the user queued this exact job")


def transition_gate(i: TransitionInput) -> Decision:
    if i.new not in TRANSITIONS[i.current]:
        return deny(f"{i.current} -> {i.new} is not allowed")
    if i.new in {"blocked", "failed", "skipped"} and not i.reason:
        return deny(f"{i.new} needs a reason")
    if i.new in {"blocked", "failed"}:
        why: list[str] = []
        if len(i.reason.split()) < 5 or i.reason.strip(" .").lower() in VAGUE:
            why.append("reason is too vague: say what stopped, where and what is needed (at least 5 words)")
        if not i.company:
            why.append("company is required")
        if not i.role or i.role.lower() in {"role not recorded", "unknown"}:
            why.append("role is required: read it from the job page before writing")
        if i.kind not in BLOCKER_KINDS:
            why.append(f"kind must be one of {sorted(BLOCKER_KINDS)}")
        u = urlparse(i.url)
        if i.url or i.new == "blocked":
            if u.scheme != "https" or not u.hostname:
                why.append("url must be the exact https page where it stopped" + (" (a failed record may leave it empty when no page was involved)" if i.new == "failed" else ""))
        if not i.next_step:
            why.append("next_step is required: the one thing that unblocks it and who does it")
        if i.new == "blocked" and i.quick_apply_only and not i.user_queued and i.kind in OFF_PLATFORM:
            why.append("quick apply only is on: record this job as skipped and save its link as a review lead for the user, not as blocked")
        if why:
            return deny(*why)
    return Decision(allow=True, reasons=["transition allowed"])
