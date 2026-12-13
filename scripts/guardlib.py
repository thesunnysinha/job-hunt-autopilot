"""Stdlib-only guard rules shared by the PreToolUse hook and the typed gates.

Best effort and fail safe: a hook cannot see page context, so these rules catch the clear cases
(passwords, codes, CAPTCHAs, unapproved email, self-approval in the panel, secrets in memory).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path

LEDGER_TTL = 15 * 60
SECRET_WORDS = re.compile(r"password|passcode|passwd|\botp\b|one[- ]time|verification code|captcha|\bcvv\b|card number|\bssn\b", re.I)
PASSWORD_FIELD = re.compile(r"type\s*=\s*['\"]?password|input\[type=password\]|autocomplete\s*=\s*['\"]?(one-time-code|current-password|new-password)", re.I)
EM = ("—", "–")
TYPING_TOOL = re.compile(r"(form_input|type_text|browser_type|fill_form|__fill$|javascript_tool|evaluate_script|browser_evaluate|browser_run_code)", re.I)
MAIL_SEND = re.compile(r"Gmail__(send_message|reply)$", re.I)
MAIL_FORWARD = re.compile(r"Gmail__forward$", re.I)
DB_WRITE = re.compile(r"db_write$|db_str_replace$", re.I)


def ledger_dir() -> Path:
    base = os.environ.get("JOBHUNT_LEDGER_DIR")
    return Path(base) if base else Path.home() / ".claude" / "job-hunt-autopilot" / "ledger"


def body_key(body: str) -> str:
    return hashlib.sha256(" ".join(body.split()).encode()).hexdigest()


def ledger_allow(body: str) -> None:
    d = ledger_dir()
    d.mkdir(parents=True, exist_ok=True)
    (d / body_key(body)).write_text(str(int(time.time())))


def ledger_consume(body: str) -> bool:
    f = ledger_dir() / body_key(body)
    try:
        ok = time.time() - int(f.read_text()) <= LEDGER_TTL
        f.unlink(missing_ok=True)
        return ok
    except (OSError, ValueError):
        return False


def _texts(obj) -> list[str]:
    if isinstance(obj, str):
        return [obj]
    if isinstance(obj, dict):
        return [t for v in obj.values() for t in _texts(v)]
    if isinstance(obj, list):
        return [t for v in obj for t in _texts(v)]
    return []


def _find(obj, keys) -> str:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k.lower() in keys and isinstance(v, str):
                return v
        for v in obj.values():
            r = _find(v, keys)
            if r:
                return r
    if isinstance(obj, list):
        for v in obj:
            r = _find(v, keys)
            if r:
                return r
    return ""


def check_tool(name: str, tool_input: dict) -> str | None:
    """Return a denial reason, or None to allow."""
    blob = json.dumps(tool_input, ensure_ascii=False)
    if MAIL_FORWARD.search(name):
        return "forwarding mail is never done automatically"
    if MAIL_SEND.search(name):
        body = _find(tool_input, {"body", "message", "text", "content", "htmlbody", "plaintextbody"})
        if not body.strip():
            return "email has no body to verify against an approved draft"
        if any(c in body for c in EM):
            return "email contains an em or en dash"
        if not ledger_consume(body):
            return "this exact text has not passed the reply or referral_send gate in the last 15 minutes (jobhunt_gates.py reply|referral_send)"
        return None
    if DB_WRITE.search(name):
        if re.search(r"inbox/", blob) and re.search(r"draftStatus\W+approved", blob):
            return "only the user approves a draft, in the panel"
        if re.search(r"referral(s|_asks)/", blob) and re.search(r"draftStatus\W+approved", blob):
            return "only the user approves a referral message, in the panel"
        if re.search(r"(referrals|referral_asks|contacts)/", blob) and re.search(r"\"(userAction|userNote|userReplyAt)\"\s*:", blob):
            return "only the user records what a contact said or did (userAction, userNote)"
        if re.search(r"profile/", blob) and re.search(r"\"uploadApproval\"\s*:", blob):
            return "only the user approves resume uploads, in the panel (uploadApproval)"
        if re.search(r"recipes/", blob) and re.search(r"\\?\"(value|answer|password|passcode|otp|code|token)\\?\"\s*:", blob, re.I):
            return "a form recipe stores field labels and sources, never a value, answer, password or code"
        if re.search(r"recipes/", blob) and re.search(r"\\?\"userDisabled\\?\"\s*:", blob):
            return "only the user turns a form recipe off or on, in the panel (userDisabled)"
        if re.search(r"queue/", blob) and re.search(r"status\W+pending", blob):
            return "only the user adds jobs to the queue"
        if re.search(r"applications/", blob) and re.search(r"\"(userAction|userNote|userReplyAt)\"\s*:", blob):
            return "only the user writes replies in the panel (userAction, userNote)"
        if re.search(r"accounts/", blob) and re.search(r"\"(password|passwd|passcode|secret|otp|token|cookie|session)\"\s*:", blob, re.I):
            return "never store a password, code, token or cookie in an account record"
        if re.search(r"memory/", blob):
            reason = memory_reason(" ".join(_texts(tool_input)))
            if reason:
                return "memory write refused: " + reason
        return None
    if TYPING_TOOL.search(name):
        if PASSWORD_FIELD.search(blob):
            return "do not touch password or one-time-code fields: hand the step to the user"
        for t in _texts(tool_input):
            if SECRET_WORDS.search(t) and len(t) < 200:
                return "do not enter passwords, codes, card details or solve CAPTCHAs: hand the step to the user"
    return None


_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE = re.compile(r"(?<!\d)(?:\+?\d[\s-]?){9,}(?!\d)")
_TOKEN = re.compile(r"(?:sk|ghp|gho|xox[bp]|AKIA)[-_A-Za-z0-9]{12,}|[?&](?:token|key|code|otp)=", re.I)


def memory_reason(text: str) -> str | None:
    if any(c in text for c in EM):
        return "contains an em or en dash"
    if _EMAIL.search(text):
        return "contains an email address"
    if _PHONE.search(text):
        return "contains a phone number"
    if _TOKEN.search(text):
        return "contains a token or secret"
    if re.search(r"\b(password|passcode|otp code|cvv)\s*(is|=|:)", text, re.I):
        return "contains a credential"
    return None
