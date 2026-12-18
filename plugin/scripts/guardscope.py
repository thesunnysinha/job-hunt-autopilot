"""Which guard rules apply to a hook event. Stdlib only.

Typing rules (passwords, codes, CAPTCHAs) apply in every session. Mail rules apply in job hunt sessions, and the
panel rules apply to writes on the user's panel and, in job hunt sessions, to every artifact write. A session becomes
a job hunt session for good once it starts one of this plugin's skills, agents or workflows, runs one of its scripts,
reads one of its files or the panel's job-hunt-config.md, or works on a known panel. Panels are known only from
job-hunt-config.md. Whenever the guard cannot tell (no session id, state it cannot read or write, no panel known,
a write that names no artifact), every rule applies.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

import guardlib

PLUGIN = Path(__file__).resolve().parents[1]
PREFIX = "job-hunt-autopilot:"
CONFIG = "job-hunt-config.md"
SLUG_LINE = re.compile(r"^\s*dashboard\s*:\s*(\S+)", re.I | re.M)
HUNT_TEXT = re.compile(r"jobhunt_|job-hunt-autopilot|job-hunt-config", re.I)


class Unknown(Exception):
    """The guard cannot read or write its state."""


def guard_dir() -> Path:
    base = os.environ.get("JOBHUNT_GUARD_DIR")
    return Path(base) if base else Path.home() / ".claude" / "job-hunt-autopilot" / "guard"


def _names(sub: str, pattern: str) -> set[str]:
    try:
        return {p.stem if p.is_file() else p.name for p in (PLUGIN / sub).glob(pattern)}
    except OSError:
        return set()


def _session_file(sid: str) -> Path:
    return guard_dir() / "sessions" / hashlib.sha256(sid.encode()).hexdigest()[:32]


def is_hunt(sid: str) -> bool:
    if not sid:
        return True
    try:
        (guard_dir() / "sessions").mkdir(parents=True, exist_ok=True)
        return _session_file(sid).exists()
    except OSError:
        return True


def mark(sid: str) -> None:
    if not sid:
        return
    try:
        (guard_dir() / "sessions").mkdir(parents=True, exist_ok=True)
        _session_file(sid).write_text("1")
    except OSError:
        pass  # is_hunt then reports the state as unreadable, so every rule applies


def _slugs_in(text: str) -> set[str]:
    return {m.strip("`'\"") for m in SLUG_LINE.findall(text or "")}


def _read_config(path: Path) -> set[str]:
    try:
        return _slugs_in(path.read_text(errors="replace")[:4000]) if path.is_file() else set()
    except OSError:
        return set()


def remember_panels(slugs: set[str]) -> None:
    if not slugs:
        return
    try:
        guard_dir().mkdir(parents=True, exist_ok=True)
        f = guard_dir() / "panels.json"
        known = set(json.loads(f.read_text())) if f.exists() else set()
        if not slugs <= known:
            f.write_text(json.dumps(sorted(known | slugs)))
    except (OSError, ValueError, TypeError):
        pass


def known_panels(cwd: str) -> set[str]:
    """Panel slugs from the remembered list and any job-hunt-config.md in the session folder or home."""
    f = guard_dir() / "panels.json"
    try:
        found = set(json.loads(f.read_text())) if f.exists() else set()
    except (OSError, ValueError, TypeError) as e:
        raise Unknown from e
    for folder in {cwd, str(Path.home())} - {""}:
        found |= _read_config(Path(folder) / CONFIG)
    return {s for s in found if isinstance(s, str) and s}


def _hunt_signal(name: str, tool_input: dict) -> bool:
    blob = json.dumps(tool_input, ensure_ascii=False)
    if name == "Skill":
        skill = str(tool_input.get("skill", ""))
        return skill.startswith(PREFIX) or skill in _names("skills", "*")
    if name in ("Agent", "Task"):
        agent = str(tool_input.get("subagent_type", ""))
        return agent.startswith(PREFIX) or agent in _names("agents", "*.md")
    if name == "Workflow":
        return str(PLUGIN) in blob or bool(HUNT_TEXT.search(blob)) or \
            any(v in _names("workflows", "*.js") for v in guardlib._texts(tool_input))
    if name == "Bash":
        cmd = str(tool_input.get("command", ""))
        return str(PLUGIN) in cmd or bool(HUNT_TEXT.search(cmd))
    if name in ("Read", "Write", "Edit"):
        path = str(tool_input.get("file_path", ""))
        return path.startswith(str(PLUGIN)) or Path(path).name == CONFIG
    return False


def _learn(name: str, tool_input: dict) -> None:
    path = str(tool_input.get("file_path", "")) if isinstance(tool_input, dict) else ""
    if Path(path).name != CONFIG:
        return
    slugs = _read_config(Path(path))
    if name == "Write":
        slugs |= _slugs_in(str(tool_input.get("content", "")))
    remember_panels(slugs)


def decide(event: dict) -> str | None:
    """Return a denial reason, or None to allow."""
    name = str(event.get("tool_name", ""))
    tool_input = event.get("tool_input") or {}
    if not isinstance(tool_input, dict):
        tool_input = {}
    sid = str(event.get("session_id") or "")
    cwd = str(event.get("cwd") or "")
    if not name.startswith("mcp__"):
        _learn(name, tool_input)
        if _hunt_signal(name, tool_input):
            mark(sid)
        return None
    hunt = is_hunt(sid)
    try:
        panels = known_panels(cwd)
    except Unknown:
        panels = set()
    slug = str(tool_input.get("slug", "") or "")
    on_panel = bool(slug) and any(p == slug or p in slug for p in panels)
    if on_panel and not hunt:
        mark(sid)
        hunt = True
    panel_rules = hunt or not panels or not slug or on_panel
    return guardlib.check_tool(name, tool_input, mail_rules=hunt, panel_rules=panel_rules)
