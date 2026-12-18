"""Which guard rules apply to a hook event. Stdlib only.

Typing rules (passwords, codes, CAPTCHAs) apply in every session. Mail rules apply in job hunt sessions, and the
panel rules apply to writes on the user's panel and, in job hunt sessions, to every artifact write.

A session becomes a job hunt session for good when any tool call or prompt names this plugin, its scripts, its
config file or one of its skills, agents or workflows, when it works on a known panel, or when its transcript shows a
plugin skill, agent or slash command. Marking more sessions than needed only costs convenience; missing one would let
mail out unchecked, so every doubt resolves to "job hunt". Panels are known only from job-hunt-config.md. Whenever
the guard cannot tell (no session id, state it cannot read or write, no panel known, a write that names no artifact,
a transcript it cannot read), every rule applies.
"""
from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

import guardlib

PLUGIN = Path(__file__).resolve().parents[1]
PREFIX = "job-hunt-autopilot:"
CONFIG = "job-hunt-config.md"
SLUG_LINE = re.compile(r"^[ \t>*_`-]*dashboard[*_`]*[ \t]*:[ \t]*(\S.*)$", re.I | re.M)
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)
HUNT_TEXT = re.compile(r"jobhunt|job-hunt-autopilot|job-hunt-config|job hunt autopilot", re.I)
# In a transcript: a plugin skill or agent started as a tool call, or a slash command, never the skill listing.
TRANSCRIPT_MARK = re.compile(r"[\"/]job-hunt-autopilot:")
TRANSCRIPT_NAME = re.compile(r'"(?:skill|subagent_type)"\s*:\s*"/?([^"]+)"')
CONTENT_KEYS = {"content", "new_string", "new_source"}
TRANSCRIPT_MAX = 64 * 1024 * 1024


def guard_dir() -> Path:
    base = os.environ.get("JOBHUNT_GUARD_DIR")
    return Path(base) if base else Path.home() / ".claude" / "job-hunt-autopilot" / "guard"


def _key(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:32]


def _names(sub: str, pattern: str) -> set[str]:
    try:
        return {p.stem if p.is_file() else p.name for p in (PLUGIN / sub).glob(pattern)}
    except OSError:
        return set()


def _store(kind: str, name: str, text: str = "1") -> bool:
    try:
        d = guard_dir() / kind
        d.mkdir(parents=True, exist_ok=True)
        tmp = d / f".{name}.{os.getpid()}"
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, d / name)
        return True
    except OSError:
        return False


def _stored(kind: str) -> list[str]:
    d = guard_dir() / kind
    if not d.exists():
        return []
    return [p.read_text(encoding="utf-8") for p in d.iterdir() if p.is_file() and not p.name.startswith(".")]


def mark(sid: str) -> None:
    if sid and not _store("sessions", _key(sid)):
        _store("failed", "mark")  # is_hunt then applies every rule; a failed write here also leaves sessions unusable


def is_hunt(sid: str, transcript: str) -> bool:
    if not sid:
        return True
    if (guard_dir() / "failed" / "mark").exists() or not _store("sessions", ".probe"):
        return True  # a mark could not be saved, so a missing one proves nothing
    if (guard_dir() / "sessions" / _key(sid)).exists():
        return True
    if _transcript_shows_hunt(transcript):
        mark(sid)
        return True
    return False


def _transcript_shows_hunt(path: str) -> bool:
    if not path:
        return False  # no transcript named: the host gave none, other signals decide
    try:
        p = Path(path)
        if not p.is_file() or p.stat().st_size > TRANSCRIPT_MAX:
            return True
        names = _names("skills", "*") | _names("agents", "*.md")
        with p.open(encoding="utf-8", errors="replace") as f:
            for line in f:
                if TRANSCRIPT_MARK.search(line) or any(n in names for n in TRANSCRIPT_NAME.findall(line)):
                    return True
                if '"tool_use"' in line and (str(PLUGIN) in line or HUNT_TEXT.search(line)):
                    return True
        return False
    except OSError:
        return True


def _slugs_in(text: str) -> set[str]:
    out = set()
    for raw in SLUG_LINE.findall(text or ""):
        value = raw.strip().strip("`'\"*_<>[]() ")
        ids = UUID.findall(value)
        if ids:
            out.update(i.lower() for i in ids)
        elif value:
            out.add(value.rstrip("/").split("/")[-1].split("?")[0])
    return {s for s in out if len(s) >= 6}


def _read_config(path: Path) -> set[str]:
    try:
        return _slugs_in(path.read_text(encoding="utf-8", errors="replace")[:8000]) if path.is_file() else set()
    except OSError:
        return set()


def _learn(path: str, extra: str = "") -> None:
    if not path or Path(path).name != CONFIG:
        return
    _store("configs", _key(path), path)
    for s in _read_config(Path(path)) | _slugs_in(extra):
        _store("panels", _key(s), s)


def known_panels(cwd: str) -> set[str]:
    """Remembered panels, plus every remembered config file and any in the session folder or home, read now."""
    found = set(_stored("panels"))
    paths = set(_stored("configs")) | {str(Path(d) / CONFIG) for d in {cwd, str(Path.home())} - {""}}
    for p in paths:
        found |= _read_config(Path(p))
    return {s for s in found if s}


def _on(slug: str, panels: set[str]) -> bool:
    s = slug.lower()
    return any(p.lower() == s or p.lower() in s or (len(s) >= 6 and s in p.lower()) for p in panels)


def _content(obj) -> list[str]:
    """Text a tool writes into a file (Write content, Edit new_string, MultiEdit edits), never a pattern or path."""
    if isinstance(obj, dict):
        return [v for k, v in obj.items() if k in CONTENT_KEYS and isinstance(v, str)] + \
            [t for k, v in obj.items() if k not in CONTENT_KEYS for t in _content(v)]
    if isinstance(obj, list):
        return [t for v in obj for t in _content(v)]
    return []


def _hunt_signal(name: str, tool_input: dict) -> bool:
    blob = " ".join(guardlib._texts(tool_input))
    if str(PLUGIN) in blob or HUNT_TEXT.search(blob):
        return True
    if name == "Skill":
        return str(tool_input.get("skill", "")).lstrip("/") in _names("skills", "*")
    if name in ("Agent", "Task"):
        return str(tool_input.get("subagent_type", "")) in _names("agents", "*.md")
    if name == "Workflow":
        return any(v in _names("workflows", "*.js") for v in guardlib._texts(tool_input))
    return False


def _prompt_signal(prompt: str) -> bool:
    if HUNT_TEXT.search(prompt or ""):
        return True
    cmd = re.match(r"\s*/([\w:-]+)", prompt or "")
    return bool(cmd) and cmd.group(1) in _names("skills", "*") | _names("workflows", "*.js")


def decide(event: dict) -> str | None:
    """Return a denial reason, or None to allow."""
    sid = str(event.get("session_id") or "")
    if event.get("hook_event_name") == "UserPromptSubmit":
        if _prompt_signal(str(event.get("prompt", ""))):
            mark(sid)
        return None
    name = str(event.get("tool_name", ""))
    tool_input = event.get("tool_input") or {}
    if not isinstance(tool_input, dict):
        tool_input = {}
    path = str(tool_input.get("file_path") or tool_input.get("path") or "")
    _learn(path, "\n".join(_content(tool_input)) if Path(path).name == CONFIG else "")
    if _hunt_signal(name, tool_input):
        mark(sid)
    if not name.startswith("mcp__"):
        return None
    try:
        panels = known_panels(str(event.get("cwd") or ""))
        hunt = is_hunt(sid, str(event.get("transcript_path") or ""))
    except (OSError, ValueError):  # state it cannot read: every rule applies
        return guardlib.check_tool(name, tool_input)
    slug = str(tool_input.get("slug", "") or "")
    on_panel = bool(slug) and _on(slug, panels)
    if on_panel and not hunt:
        mark(sid)
        hunt = True
    mail_rules = hunt or not panels
    panel_rules = hunt or not panels or not slug or on_panel
    return guardlib.check_tool(name, tool_input, mail_rules=mail_rules, panel_rules=panel_rules)
