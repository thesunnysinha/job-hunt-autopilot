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


SESSION_TTL = 24 * 3600
PLUGIN = "job-hunt-autopilot"
_HUNT_SCRIPT = re.compile(r"\bjobhunt_\w+\.py|job-hunt-autopilot", re.I)
_CONFIG_SLUG = re.compile(r"^\s*dashboard\s*:\s*(\S+)", re.M)


def ledger_dir() -> Path:
    base = os.environ.get("JOBHUNT_LEDGER_DIR")
    return Path(base) if base else Path.home() / ".claude" / "job-hunt-autopilot" / "ledger"


def body_key(body: str) -> str:
    return hashlib.sha256(" ".join(body.split()).encode()).hexdigest()


def ledger_allow(body: str, files: int = 0) -> None:
    d = ledger_dir()
    d.mkdir(parents=True, exist_ok=True)
    (d / body_key(body)).write_text(json.dumps({"t": int(time.time()), "files": int(files)}))


def ledger_consume(body: str, files: int = 0) -> bool:
    """True once if this exact text passed a send gate in the last 15 minutes with at least `files` attachments allowed."""
    f = ledger_dir() / body_key(body)
    try:
        raw = f.read_text().strip()
        rec = json.loads(raw) if raw.startswith("{") else {"t": int(raw), "files": 0}
        ok = time.time() - int(rec["t"]) <= LEDGER_TTL and files <= int(rec.get("files", 0))
        f.unlink(missing_ok=True)
        return ok
    except (OSError, ValueError, KeyError, TypeError):
        return False


def _attachments(tool_input: dict) -> int:
    for k, v in (tool_input or {}).items():
        if k.lower() in {"attachments", "attachment", "files"} and isinstance(v, list):
            return len(v)
    return 0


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
        if not ledger_consume(body, _attachments(tool_input)):
            return "this exact text (and its attachment) has not passed the reply or referral_send gate in the last 15 minutes (jobhunt_gates.py reply|referral_send)"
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


# Scope: the mail and panel rules belong to the job hunt, so they apply only in sessions that run it.
# A session counts as a hunt session once it starts a plugin skill, agent or script, a plugin slash
# command, or touches the panel. Typing rules (passwords, codes, CAPTCHAs) apply in every session.
# When the guard cannot tell (no session id, unreadable state) it applies every rule: it fails closed.

def sessions_dir() -> Path:
    return ledger_dir().parent / "sessions"


def _session_file(session_id: str) -> Path:
    return sessions_dir() / hashlib.sha256(session_id.encode()).hexdigest()


def mark_session(session_id: str) -> None:
    if not session_id:
        return
    try:
        d = sessions_dir()
        d.mkdir(parents=True, exist_ok=True)
        _session_file(session_id).write_text(str(int(time.time())))
    except OSError:
        pass  # unmarked sessions stay fully guarded (see guarded)


def is_hunt_session(session_id: str) -> bool:
    try:
        t = int(_session_file(session_id).read_text().strip())
    except (OSError, ValueError):
        return False
    return time.time() - t <= SESSION_TTL


def panel_slug(cwd: str | None) -> str:
    """The panel's artifact slug from job-hunt-config.md in the session's folder, or ""."""
    for base in filter(None, [os.environ.get("JOBHUNT_CONFIG_DIR"), cwd]):
        try:
            m = _CONFIG_SLUG.search((Path(base) / "job-hunt-config.md").read_text(errors="ignore"))
        except OSError:
            continue
        if m:
            return m.group(1)
    return ""


def _slug_of(tool_input: dict) -> str:
    return _find(tool_input, {"slug", "artifact", "artifact_id", "artifactid"})


def starts_hunt(name: str, tool_input: dict, slug: str = "", prompt: str = "") -> bool:
    """True when this call or prompt belongs to the job hunt."""
    if prompt:
        return PLUGIN in prompt.lower()
    ti = tool_input or {}
    if name == "Skill":
        return str(ti.get("skill", "")).startswith(PLUGIN + ":")
    if name in ("Agent", "Task"):
        return str(ti.get("subagent_type", "")).startswith(PLUGIN + ":")
    if name == "Bash":
        return bool(_HUNT_SCRIPT.search(str(ti.get("command", ""))))
    return bool(slug) and _slug_of(ti) == slug


def guarded(name: str, tool_input: dict, session_id: str, slug: str = "") -> bool:
    """Whether the mail and panel rules apply to this call."""
    if not (MAIL_SEND.search(name) or MAIL_FORWARD.search(name) or DB_WRITE.search(name)):
        return True
    if not session_id or is_hunt_session(session_id):
        return True
    return bool(slug) and DB_WRITE.search(name) is not None and _slug_of(tool_input) == slug
