"""safety gate: actions that are denied or need approval."""
from __future__ import annotations

from typing import Literal

from pydantic import Field

from ..common import Decision, Strict, deny


Action = Literal[
    "type_password", "type_otp", "solve_captcha", "bypass_bot_check", "complete_human_check", "create_account",
    "submit_application", "send_message", "accept_terms", "follow_company",
    "decline_cookies", "upload_file", "leave_platform", "edit_platform_profile", "payment", "read_mail", "send_reply", "share_otp_with_user",
]
ALWAYS_DENY = {"type_password", "type_otp", "solve_captcha", "bypass_bot_check", "payment"}
NEEDS_APPROVAL = {"create_account", "send_message", "send_reply", "accept_terms", "upload_file"}
# Kinds the user may always allow on the panel (profile alwaysAllow): uploads of their own base resume and following
# a company. Profile updates have their own standing yes, autoFixProfiles. Sends, accounts and terms speak or sign for
# the user, so they need a yes each time.


class SafetyInput(Strict):
    action: Action
    hunt_authorized: bool = False
    user_approved: bool = False
    quick_apply_only: bool = False
    user_queued: bool = False
    field: str = ""
    auto_fix_profiles: bool = False
    file_version: str = Field("", description="upload_file: checksum of the base resume the file was made from")
    approved_version: str = Field("", description="upload_file: profile uploadApproval.version, set only by the user on the panel")
    file_kind: str = Field("", description="upload_file: resume or cover_letter; only a resume can be always allowed")
    base_version: str = Field("", description="upload_file: profile baseResumeVersion.version, the user's current base resume")
    tailor_allowed: bool | None = Field(None, description="upload_file of a tailored file: the tailor gate result")
    user_allowed_check: bool = Field(False, description="complete_human_check: the runtime's own per-check tool answered that the user allowed this one check")
    own_browser: bool = Field(False, description="complete_human_check: the check is in the run's own browser, not the user's Chrome")
    always_allowed: bool = Field(False, description="profile alwaysAllow holds this action: the user pressed Always allow for this kind on the panel")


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
    if i.action == "complete_human_check":
        if not i.own_browser:
            return deny("a human check in the user's own Chrome is theirs: park the job and list it for them")
        if not i.user_allowed_check:
            return deny("only the user can allow a human check, one check at a time, through the runtime's own allow tool; otherwise park the job and list it for them")
        return Decision(allow=True, reasons=["the user allowed this one check"],
                        flags=["use the page's own controls only; no scripts, no solving service, no typed text answers"])
    if i.action in ALWAYS_DENY:
        return deny(f"{i.action} is never done by Claude; hand it to the user")
    if i.action == "submit_application":
        return Decision(allow=True, reasons=["hunt authorized"]) if i.hunt_authorized else deny("hunt not started by the user")
    if i.action == "upload_file" and i.tailor_allowed is False:
        return deny("the tailor gate refused this file")
    if i.action == "upload_file" and not i.user_approved:
        return _upload(i)
    if i.action in NEEDS_APPROVAL and not i.user_approved:
        each = " each time; it can't be always allowed" if i.always_allowed else ""
        return deny(f"{i.action} needs explicit user approval in chat{each}")
    if i.action == "follow_company" and not (i.user_approved or i.always_allowed):
        return deny("do not follow companies unless the user asked")
    return Decision(allow=True, reasons=["permitted"])


def _upload(i: SafetyInput) -> Decision:
    """A standing upload approval covers one resume version, the one the user approved on the panel, or every
    version of the user's own base resume once they pressed Always allow."""
    if i.always_allowed and i.file_kind == "resume" and i.file_version and i.file_version == i.base_version:
        return Decision(allow=True, reasons=["the user always allows uploads of their base resume on the panel"])
    if i.always_allowed and i.file_kind == "resume" and (not i.file_version or not i.base_version):
        return deny("the resume version of this file or of the base resume is unknown, so it may not be the user's base resume; ask the user")
    if not i.approved_version:
        return deny("upload_file needs explicit user approval in chat, or the user approving this resume version on the panel")
    if not i.file_version:
        return deny("the resume version of this file is unknown, so the panel approval cannot cover it; ask the user")
    if i.base_version and i.file_version != i.base_version:
        return deny("this file was made from an older base resume; ask the user")
    if i.file_version != i.approved_version:
        return deny("the base resume changed since the user approved uploads; ask them to approve the new version on the panel")
    return Decision(allow=True, reasons=["the user approved uploads of this resume version on the panel"])
