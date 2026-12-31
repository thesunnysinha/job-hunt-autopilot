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
# Why an application is blocked or failed. The transition gate and the guard share this list.
BLOCKER_KINDS = {"captcha", "login", "signup", "password", "otp", "upload", "form", "external", "answer", "unconfirmed",
                 "time_budget", "other"}
APPLICATION_PATH = re.compile(r"^/*applications/")
SECRET_WORDS = re.compile(r"password|passcode|passwd|\botp\b|one[- ]time|verification code|captcha|\bcvv\b|card number|\bssn\b", re.I)
PASSWORD_FIELD = re.compile(r"type\s*=\s*['\"]?password|input\[type=password\]|autocomplete\s*=\s*['\"]?(one-time-code|current-password|new-password)", re.I)
EM = ("—", "–")
TYPING_TOOL = re.compile(r"(form_input|type_text|browser_type|fill_form|__fill$|javascript_tool|evaluate_script|browser_evaluate|browser_run_code|claude[-_]in[-_]chrome__(computer|browser_batch)$)", re.I)
CHROME = re.compile(r"claude[-_]in[-_]chrome__", re.I)
DIGIT_RUN = re.compile(r"\d+(?:[\s.\-/\u00a0]+\d+)*")
MAIL_SEND = re.compile(r"Gmail__(send_message|reply)$", re.I)
MAIL_FORWARD = re.compile(r"Gmail__forward$", re.I)
DB_WRITE = re.compile(r"db_write$|db_str_replace$", re.I)
DB_WRITE_FILES = re.compile(r"db_write_files$", re.I)
# Collections with fields only the user may write; a write from a local file hides its fields from the guard.
USER_GUARDED = re.compile(r"^(profile|inbox|referrals|referral_asks|contacts|recipes|queue|applications|accounts|memory|outreach)/")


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


def _texts(obj, numbers: bool = False) -> list[str]:
    if isinstance(obj, str):
        return [obj]
    if numbers and isinstance(obj, (int, float)) and not isinstance(obj, bool):
        return [str(obj)]
    if isinstance(obj, dict):
        return [t for v in obj.values() for t in _texts(v, numbers)]
    if isinstance(obj, list):
        return [t for v in obj for t in _texts(v, numbers)]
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


# Fields whose rules depend on the whole value. A partial edit (db_str_replace) could build a refused value from
# allowed pieces, so these are only written with db_write.
STR_REPLACE_REFUSED = {"draftStatus", "status", "approvedBody", "approvedAt", "userAction", "userNote", "userReplyAt",
                       "uploadApproval", "alwaysAllow", "userDisabled"}


def check_application_write(data: dict) -> str | None:
    """Why this application write is refused, or None. Only a write that sets status blocked or failed is checked:
    a merge that leaves status alone keeps what the record already has."""
    if not isinstance(data, dict) or data.get("status") not in ("blocked", "failed"):
        return None
    need = []
    if not (isinstance(data.get("blockedKind"), str) and data["blockedKind"] in BLOCKER_KINDS):
        need.append("blockedKind, one of " + ", ".join(repr(k) for k in sorted(BLOCKER_KINDS))
                    + " (a job waiting on a question is 'answer', with waitingOn)")
    if not _filled(data.get("reason")):
        need.append("reason (one sentence: what stopped and what is needed)")
    if not _filled(data.get("nextStep")):
        need.append("nextStep (the one thing that unblocks it and who does it)")
    if not need:
        return None
    return f"a {data['status']} record needs, in this same write: " + "; ".join(need)


def _filled(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _parsed(value):
    """A tool argument that arrived as JSON text, decoded; anything else as it is."""
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value)
    except ValueError:
        return value


def _application_writes_reason(tool_input: dict) -> str | None:
    """check_application_write over every applications/ document a db_write touches, batched or not."""
    ops = _parsed(tool_input.get("ops"))
    if isinstance(ops, str):
        return "send ops as a list, so each application record can be checked" if "applications/" in ops else None
    refused = []
    for op in ops if isinstance(ops, list) else [tool_input]:
        if not isinstance(op, dict) or op.get("op") == "delete":
            continue
        path = str(op.get("path", ""))
        if not APPLICATION_PATH.search(path):
            continue
        data = _parsed(op.get("data"))
        reason = "send data as an object, so it can be checked" if isinstance(data, str) else check_application_write(data)
        if reason:
            refused.append(f"{path}: {reason}")
    return ". ".join(refused) or None


def check_tool(name: str, tool_input: dict, mail_rules: bool = True, panel_rules: bool = True) -> str | None:
    """Return a denial reason, or None to allow. The hook turns mail and panel rules off outside job hunt work
    (guardscope); typing rules always apply."""
    blob = json.dumps(tool_input, ensure_ascii=False)
    if not mail_rules and (MAIL_FORWARD.search(name) or MAIL_SEND.search(name)):
        return None
    if not panel_rules and (DB_WRITE_FILES.search(name) or DB_WRITE.search(name)):
        return None
    if MAIL_FORWARD.search(name):
        return "forwarding mail is never done automatically"
    if MAIL_SEND.search(name):
        body = _find(tool_input, {"body", "message", "text", "content", "htmlbody", "plaintextbody"})
        if not body.strip():
            return "email has no body to verify against an approved draft"
        if any(c in body for c in EM):
            return "email contains an em or en dash"
        if not ledger_consume(body, _attachments(tool_input)):
            return "this exact text (and its attachment) has not passed the reply, referral_send or outreach_send gate in the last 15 minutes (jobhunt_gates.py reply|referral_send|outreach_send)"
        return None
    if DB_WRITE_FILES.search(name):
        for f in tool_input.get("files") or []:
            if isinstance(f, dict) and USER_GUARDED.search(str(f.get("path", ""))):
                return f"write {f.get('path')} with db_write, not from a local file, so its fields can be checked"
        return None
    if DB_WRITE.search(name):
        field = tool_input.get("field")
        if isinstance(field, str):  # db_str_replace edits part of one field, so the rules below cannot see its result
            if field in STR_REPLACE_REFUSED:
                return f"write {field} with db_write, so the guard sees the whole new value"
            if str(tool_input.get("path", "")).startswith("memory/"):
                return "write memory with db_write, so the guard sees the whole new text"
            if APPLICATION_PATH.search(str(tool_input.get("path", ""))) and (
                    field == "blockedKind" or field in ("reason", "nextStep") and not _filled(tool_input.get("new_str"))):
                return f"write {field} with db_write, so the guard sees the whole new value"
            blob += json.dumps({"path": tool_input.get("path"), "data": {field: tool_input.get("new_str")}}, ensure_ascii=False)
        if re.search(r"inbox/", blob) and re.search(r"draftStatus\W+approved", blob):
            return "only the user approves a draft, in the panel"
        if re.search(r"referral(s|_asks)/", blob) and re.search(r"draftStatus\W+approved", blob):
            return "only the user approves a referral message, in the panel"
        if re.search(r"outreach/", blob) and re.search(r"draftStatus\W+approved", blob):
            return "only the user approves an outreach message, in the panel"
        if re.search(r"(inbox|referrals|referral_asks|outreach)/", blob) and re.search(r"\\*\"(approvedBody|approvedAt|approvedKind|approvedTo)\\*\"\s*:", blob):
            return "only the user approves a draft, in the panel, so the approved text is theirs to change"
        if re.search(r"(referrals|referral_asks|contacts|outreach)/", blob) and re.search(r"\\*\"(userAction|userNote|userReplyAt)\\*\"\s*:", blob):
            return "only the user records what a contact said or did (userAction, userNote)"
        if re.search(r"profile/", blob) and re.search(r"\\*\"uploadApproval\\*\"\s*:", blob):
            return "only the user approves resume uploads, in the panel (uploadApproval)"
        if re.search(r"profile/", blob) and re.search(r"\\*\"alwaysAllow\\*\"\s*:", blob):
            return "only the user turns Always allow on or off, in the panel (alwaysAllow)"
        if re.search(r"recipes/", blob) and re.search(r"\\*\"(value|answer|password|passcode|otp|code|token)\\*\"\s*:", blob, re.I):
            return "a form recipe stores field labels and sources, never a value, answer, password or code"
        if re.search(r"recipes/", blob) and re.search(r"\\*\"userDisabled\\*\"\s*:", blob):
            return "only the user turns a form recipe off or on, in the panel (userDisabled)"
        if re.search(r"queue/", blob) and re.search(r"status\W+pending", blob):
            return "only the user adds jobs to the queue"
        if re.search(r"applications/", blob) and re.search(r"\\*\"(userAction|userNote|userReplyAt)\\*\"\s*:", blob):
            return "only the user writes replies in the panel (userAction, userNote)"
        if re.search(r"accounts/", blob) and re.search(r"\\*\"(password|passwd|passcode|secret|otp|token|cookie|session)\\*\"\s*:", blob, re.I):
            return "never store a password, code, token or cookie in an account record"
        if re.search(r"memory/", blob):
            reason = memory_reason(" ".join(_texts(tool_input)))
            if reason:
                return "memory write refused: " + reason
        return _application_writes_reason(tool_input)
    if TYPING_TOOL.search(name):
        texts = _chrome_typed(name, tool_input) if CHROME.search(name) else _texts(tool_input, numbers=True)
        if PASSWORD_FIELD.search(json.dumps(texts, ensure_ascii=False)):
            return "do not touch password or one-time-code fields: hand the step to the user"
        for t in texts:
            if (SECRET_WORDS.search(t) and len(t) < 200) or _has_card(t):
                return "do not enter passwords, codes, card details or solve CAPTCHAs: hand the step to the user"
    return None


def _luhn(digits: str) -> bool:
    total = 0
    for i, c in enumerate(reversed(digits)):
        d = int(c) * (2 if i % 2 else 1)
        total += d - 9 if d > 9 else d
    return total % 10 == 0


def _has_card(text: str) -> bool:
    """True when the text holds a card number: 13 to 19 digits starting 3 to 6 that pass the Luhn check, written
    whole or in groups (spaces, dots, dashes or slashes), also when more digits follow, such as a CVV or expiry."""
    for m in DIGIT_RUN.finditer(text):
        groups = re.findall(r"\d+", m.group())
        for a in range(len(groups)):
            if groups[a][0] not in "3456":
                continue
            joined = ""
            for g in groups[a:]:
                joined += g
                if len(joined) > 19:
                    break
                if len(joined) >= 13 and _luhn(joined):
                    return True
    return False


def _chrome_typed(name: str, tool_input: dict) -> list[str]:
    """The strings a Claude in Chrome call types into the page, and the summary that names its target.
    Clicks, navigation, finds and screenshots type nothing, so they are not screened. Input it cannot read is
    screened in full, so the check fails closed."""
    tool = name.rsplit("__", 1)[-1].lower()
    if tool == "browser_batch":
        actions = tool_input.get("actions")
        if isinstance(actions, str):
            try:
                actions = json.loads(actions)
            except ValueError:
                return _texts(tool_input, numbers=True)
        if not isinstance(actions, list):
            return _texts(tool_input, numbers=True)
        out: list[str] = []
        for item in actions:
            if not (isinstance(item, dict) and isinstance(item.get("input"), dict)):
                out += _texts(item, numbers=True)
                continue
            sub = str(item.get("name") or item.get("tool") or "")
            out += _chrome_typed("claude-in-chrome__" + sub, item["input"]) if sub.lower() != "browser_batch" \
                else _texts(item, numbers=True)
        out.append(" ".join(d for t in out for d in re.findall(r"\d+", t)))  # a card typed in pieces is still a card
        return out
    if tool == "computer":
        action = str(tool_input.get("action", "")).lower()
        if action not in {"type", "key"}:
            return []
        text = str(tool_input.get("text") or "")
        out = [text, str(tool_input.get("action_summary") or "")]
        if action == "key":  # a secret pressed one key at a time is still a secret
            out.append("".join(k for k in text.split() if len(k) == 1))
        return out
    if TYPING_TOOL.search("__" + tool):  # form_input, javascript_tool and the like: every value, as before
        return _texts(tool_input, numbers=True)
    return []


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
