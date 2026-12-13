"""Stdlib-only guard rules shared by the PreToolUse hook and the typed gates.

Best effort and fail safe: a hook cannot see page context, so these rules catch the clear cases
(passwords, codes, CAPTCHAs, unapproved email, self-approval in the panel, secrets in memory).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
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
DB_ANY = re.compile(r"db_(get|list|query|write|str_replace)$", re.I)
# the panel's own collections: a call that names one is panel work, whatever artifact it names
PANEL_PATH = re.compile(r"(?<![\w-])(accounts|answers|applications|contacts|crawl|handoffs|inbox|insights|lanes|leads|memory|meta|platforms|preps|profile|queue|recipes|referral_asks|referrals|runs|schedule)/")


PLUGIN = "job-hunt-autopilot"
USER_FIELDS = {"draftStatus", "userAction", "userNote", "userReplyAt", "uploadApproval", "userDisabled"}
_HUNT_SCRIPT = re.compile(r"\bjobhunt_\w+\.py|job-hunt-autopilot", re.I)
_CONFIG_SLUG = re.compile(r"^[ \t]*dashboard[ \t]*:[ \t]*(\S+)", re.M)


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


def check_tool(name: str, tool_input) -> str | None:
    """Return a denial reason, or None to allow. Input the rules cannot read is refused for the tools they cover."""
    try:
        return _check_tool(name, tool_input)
    except Exception:
        if MAIL_SEND.search(name) or MAIL_FORWARD.search(name) or DB_WRITE.search(name) or TYPING_TOOL.search(name):
            return "the guard could not read this call, so it is refused"
        return None


def _check_tool(name: str, tool_input) -> str | None:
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
        if isinstance(tool_input, dict) and tool_input.get("field") and tool_input.get("path"):
            # db_str_replace names the field apart from its new text: check it as the write it makes
            field = str(tool_input["field"]).rsplit(".", 1)[-1].rsplit("/", 1)[-1]
            path = str(tool_input["path"])
            if (re.search(r"(^|/)(memory|accounts|recipes)/", path) or field in USER_FIELDS
                    or (re.search(r"(^|/)queue/", path) and field == "status")):
                return "write this field with db_write and its full value, not db_str_replace (only the user writes user fields; memory, accounts and recipes are checked whole)"
            as_write = {"ops": [{"path": str(tool_input["path"]), "data": {field: str(tool_input.get("new_str", ""))}}]}
            reason = _check_tool("db_write", as_write)
            if reason:
                return reason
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
# A session counts as a hunt session once it starts a plugin skill, agent or script, names the plugin
# in a prompt, or touches the panel, and it stays one for good. Typing rules (passwords, codes,
# CAPTCHAs) apply in every session. Whenever the guard cannot tell (no session id, session state it
# cannot read or write, no known panel) it applies every rule: it fails closed.

_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)
_PLUGIN_WORDS = re.compile(r"job[\s_-]*hunt[\s_-]*autopilot", re.I)


def _plugin_names() -> set[str]:
    """The plugin's own skill and agent names, so a bare `check-inbox` counts as well as the prefixed one."""
    root = Path(__file__).resolve().parent.parent
    names = {p.name for p in (root / "skills").glob("*") if p.is_dir()}
    names |= {p.stem for p in (root / "agents").glob("*.md")}
    names |= {p.stem for p in (root / "workflows").glob("*.js")}
    return names


def sessions_dir() -> Path:
    return ledger_dir().parent / "sessions"


def _session_file(session_id: str) -> Path:
    return sessions_dir() / hashlib.sha256(session_id.encode()).hexdigest()


def _write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".%d.tmp" % os.getpid())
    tmp.write_text(text)
    os.replace(tmp, path)


def _fallback_file(session_id: str) -> Path:
    key = (str(ledger_dir()) + "\0" + session_id).encode()
    return Path(tempfile.gettempdir()) / ("job-hunt-autopilot-session-" + hashlib.sha256(key).hexdigest())


def mark_session(session_id: str) -> bool:
    """Record a hunt session, with a second copy in the temp folder. False when neither could be written."""
    if not session_id:
        return False
    ok = False
    for f in (_session_file(session_id), _fallback_file(session_id)):
        try:
            _write_atomic(f, str(int(time.time())))
            ok = True
        except OSError:
            pass
    return ok


def _transcript_names_plugin(transcript_path) -> bool:
    """True when the conversation so far mentions the plugin: covers forked or resumed sessions and lost marks."""
    if not isinstance(transcript_path, str) or not transcript_path:
        return False
    tail = b""
    try:
        if os.path.getsize(transcript_path) > (32 << 20):
            return True  # too long to read inside the hook's time limit: guard
        with open(transcript_path, "rb") as fh:
            while True:
                chunk = fh.read(1 << 20)
                if not chunk:
                    return False
                if _PLUGIN_WORDS.search((tail + chunk).decode("utf-8", "ignore")):
                    return True
                tail = chunk[-64:]
    except OSError:
        return True  # a transcript that cannot be read cannot show the session is unrelated: guard


def is_hunt_session(session_id: str, transcript_path=None) -> bool:
    """True for a marked session or one whose transcript names the plugin, and whenever the state cannot be trusted."""
    for f in (_session_file(session_id), _fallback_file(session_id)):
        try:
            f.read_text()
            return True
        except FileNotFoundError:
            pass
        except OSError:
            return True
    if _transcript_names_plugin(transcript_path):
        mark_session(session_id)
        return True
    try:  # marks may have been lost when the state folder cannot take a write: guard
        probe = sessions_dir() / (".probe.%d" % os.getpid())
        _write_atomic(probe, "1")
        probe.unlink()
        return False
    except OSError:
        return True


def _norm_slug(value: str) -> str:
    """An artifact slug from a bare slug, a backquoted one or an artifact URL; UUIDs compare by UUID."""
    v = str(value or "").strip().strip("`'\"<>").rstrip("/")
    ids = _UUID.findall(v)
    if ids:
        return ids[-1].lower()  # the artifact id ends an artifact URL
    return v.rsplit("/", 1)[-1].lower()


def _panels_file() -> Path:
    return ledger_dir().parent / "panels"


def panel_slugs(cwd: str | None) -> set[str]:
    """Every panel slug the guard knows: job-hunt-config.md in JOBHUNT_CONFIG_DIR or the session's folder,
    plus every panel seen before (kept so sessions started elsewhere still know it)."""
    found = set()
    for base in filter(None, [os.environ.get("JOBHUNT_CONFIG_DIR"), cwd if isinstance(cwd, str) else None]):
        try:
            m = _CONFIG_SLUG.search((Path(base) / "job-hunt-config.md").read_text(errors="ignore"))
        except OSError:
            continue
        if m and _norm_slug(m.group(1)):
            found.add(_norm_slug(m.group(1)))
    known = _known_panels()
    for slug in found - known:
        learn_panel(slug)
    return known | found


def _known_panels() -> set[str]:
    try:
        return {line.strip() for line in _panels_file().read_text().splitlines() if line.strip()}
    except OSError:
        return set()


def _names_panel_collection(tool_input) -> bool:
    """A path like `inbox/t1`, or a db_list or db_query collection named `inbox`."""
    if PANEL_PATH.search(json.dumps(tool_input, ensure_ascii=False)):
        return True
    coll = str(tool_input.get("collection", "")).strip("/") if isinstance(tool_input, dict) else ""
    return bool(coll) and PANEL_PATH.fullmatch(coll + "/") is not None


def learn_panel(slug: str) -> None:
    """Remember an artifact that hunt work used as the panel, so later sessions guard it too.
    One short append per slug, so hooks running side by side never drop each other's lines."""
    if not slug or "\n" in slug or slug in _known_panels():
        return
    try:
        f = _panels_file()
        f.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(f, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        try:
            os.write(fd, (slug + "\n").encode())
        finally:
            os.close(fd)
    except OSError:
        pass


def touches_panel(name: str, tool_input, slugs) -> bool:
    """A db call on a known panel, on any artifact while none is known, or naming a panel collection."""
    if not DB_ANY.search(name):
        return False
    if not slugs or _slug_of(tool_input) in slugs:
        return True
    return _names_panel_collection(tool_input)


def _slug_of(tool_input: dict) -> str:
    return _norm_slug(_find(tool_input, {"slug", "artifact", "artifact_id", "artifactid", "url"}))


def starts_hunt(name: str, tool_input, slugs=frozenset(), prompt: str = "", agent_type: str = "") -> bool:
    """True when this call, prompt or agent belongs to the job hunt."""
    own = _plugin_names()
    if agent_type and (agent_type.startswith(PLUGIN + ":") or agent_type in own):
        return True
    if prompt:
        return bool(_PLUGIN_WORDS.search(prompt)) or any(re.search(r"(^|\s)/(%s)\b" % re.escape(n), prompt) for n in own)
    ti = tool_input if isinstance(tool_input, dict) else {}
    if name == "Skill":
        skill = str(ti.get("skill", ""))
        return skill.startswith(PLUGIN + ":") or skill in own
    if name in ("Agent", "Task"):
        agent = str(ti.get("subagent_type", ""))
        return agent.startswith(PLUGIN + ":") or agent in own
    if name == "Bash":
        return bool(_HUNT_SCRIPT.search(str(ti.get("command", ""))))
    if name in ("Workflow", "Read"):
        return bool(_PLUGIN_WORDS.search(json.dumps(ti, ensure_ascii=False)) or _HUNT_SCRIPT.search(json.dumps(ti)))
    if DB_ANY.search(name):  # panel work marks the session; a call on an unknown artifact is guarded, not marked
        return (bool(slugs) and _slug_of(ti) in slugs) or _names_panel_collection(ti)
    return False


def guarded(name: str, tool_input, session_id: str, slugs=frozenset(), transcript_path=None) -> bool:
    """Whether the mail and panel rules apply to this call."""
    is_db = DB_WRITE.search(name) is not None
    if not (MAIL_SEND.search(name) or MAIL_FORWARD.search(name) or is_db):
        return True
    if not session_id or is_hunt_session(session_id, transcript_path):
        return True
    return is_db and touches_panel(name, tool_input, slugs)  # panel writes are guarded in any session
