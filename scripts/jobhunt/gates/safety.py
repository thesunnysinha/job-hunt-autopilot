"""safety gate: actions that are denied or need approval."""
from __future__ import annotations

from typing import Literal

from ..common import Decision, Strict, deny


Action = Literal[
    "type_password", "type_otp", "solve_captcha", "bypass_bot_check", "create_account",
    "submit_application", "send_message", "accept_terms", "follow_company",
    "decline_cookies", "upload_file", "leave_platform", "edit_platform_profile", "payment", "read_mail", "send_reply", "share_otp_with_user",
]
ALWAYS_DENY = {"type_password", "type_otp", "solve_captcha", "bypass_bot_check", "payment"}
NEEDS_APPROVAL = {"create_account", "send_message", "send_reply", "accept_terms", "upload_file"}


class SafetyInput(Strict):
    action: Action
    hunt_authorized: bool = False
    user_approved: bool = False
    quick_apply_only: bool = False
    user_queued: bool = False
    field: str = ""
    auto_fix_profiles: bool = False


def safety_gate(i: SafetyInput) -> Decision:
    if i.action in ("leave_platform", "create_account") and i.quick_apply_only and not i.user_queued:
        return deny(f"{i.action}: quick apply only is on, so applications stay on the job platform; record the job as skipped")
    if i.action == "leave_platform":
        return Decision(allow=True, reasons=["leaving the platform is allowed after the link check"])
    if i.action == "edit_platform_profile":
        if i.field in ("login", "password", "email", "phone", "contact", "resume"):
            return deny(f"{i.field} is never changed automatically: hand it to the user")
        if i.user_approved:
            return Decision(allow=True, reasons=["user approved editing this profile field"])
        if i.auto_fix_profiles and i.field in ("headline", "summary", "skills", "preferences"):
            return Decision(allow=True, reasons=["autoFixProfiles is on and this field is copied from the base profile"])
        return deny("editing a platform profile needs autoFixProfiles for headline, summary, skills or preferences, or the user's approval")
    if i.action in ALWAYS_DENY:
        return deny(f"{i.action} is never done by Claude; hand it to the user")
    if i.action == "submit_application":
        return Decision(allow=True, reasons=["hunt authorized"]) if i.hunt_authorized else deny("hunt not started by the user")
    if i.action in NEEDS_APPROVAL and not i.user_approved:
        return deny(f"{i.action} needs explicit user approval in chat")
    if i.action == "follow_company":
        return deny("do not follow companies unless the user asked")
    return Decision(allow=True, reasons=["permitted"])
