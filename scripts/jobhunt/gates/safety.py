"""safety gate: actions that are denied or need approval."""
from __future__ import annotations

from typing import Literal

from ..common import Decision, Strict, deny


Action = Literal[
    "type_password", "type_otp", "solve_captcha", "bypass_bot_check", "create_account",
    "submit_application", "send_message", "accept_terms", "follow_company",
    "decline_cookies", "upload_file", "payment", "read_mail", "send_reply", "share_otp_with_user",
]
ALWAYS_DENY = {"type_password", "type_otp", "solve_captcha", "bypass_bot_check", "payment"}
NEEDS_APPROVAL = {"create_account", "send_message", "send_reply", "accept_terms", "upload_file"}


class SafetyInput(Strict):
    action: Action
    hunt_authorized: bool = False
    user_approved: bool = False


def safety_gate(i: SafetyInput) -> Decision:
    if i.action in ALWAYS_DENY:
        return deny(f"{i.action} is never done by Claude; hand it to the user")
    if i.action == "submit_application":
        return Decision(allow=True, reasons=["hunt authorized"]) if i.hunt_authorized else deny("hunt not started by the user")
    if i.action in NEEDS_APPROVAL and not i.user_approved:
        return deny(f"{i.action} needs explicit user approval in chat")
    if i.action == "follow_company":
        return deny("do not follow companies unless the user asked")
    return Decision(allow=True, reasons=["permitted"])
