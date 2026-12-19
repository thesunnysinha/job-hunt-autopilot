"""Which guard rules apply to a hook event. Stdlib only.

Typing rules (passwords, codes, CAPTCHAs) apply in every session. Mail rules apply in job hunt sessions, and the
panel rules apply to writes on the user's panel and, in job hunt sessions, to every artifact write.

A session becomes a job hunt session for good when it does plugin work: a plugin skill, agent, workflow or slash
command, a tool call that runs or opens the plugin, its scripts or its config file, a write to a known panel, a read of
the panel's drafts (inbox, referrals, referral asks, outreach), or such work in its transcript. Talk about the plugin is
not work: a prompt's words, a chat or session message, or another panel read never marks a session, so the user's own
approved mail in other conversations goes out. Inside hunt work every doubt resolves to "job hunt". Panels are known
only from job-hunt-config.md. Whenever the guard cannot tell (no session id, state it cannot read or write, a write
that names no artifact, a transcript it cannot read), every rule applies, and while no panel is known the panel rules
cover every artifact write.

Marks written before talk stopped counting (they hold "1") are checked again against the transcript.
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
SLUG_LINE = re.compile(r"^[ \t>*_`-]*dashboard[*_`]*[ \t]*:[ \t]*(\S.*)$", re.I | re.M)
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)
HUNT_TEXT = re.compile(r"jobhunt|job-hunt-autopilot|job-hunt-config|job hunt autopilot", re.I)
# In a transcript: a plugin skill or agent started as a tool call, or a slash command, never the skill listing.
TRANSCRIPT_MARK = re.compile(r"[\"/]job-hunt-autopilot:")
TRANSCRIPT_NAME = re.compile(r'"(?:skill|subagent_type)"\s*:\s*"/?([^"]+)"')
CONTENT_KEYS = {"content", "new_string", "new_source"}
TRANSCRIPT_MAX = 64 * 1024 * 1024
MARK = "work"  # marks from plugin work; older marks ("1") may come from talk alone
# Servers whose tools only talk (chat, messages to other sessions, notes), never run or open anything.
TALK_SERVERS = re.compile(r"^mcp__(hearthbot|claude-code-remote|memory)__")
# Keys of any other MCP tool's input that are talk; every other key may name what the tool runs or opens.
TALK_KEYS = {"message", "text", "body", "note", "notes", "title", "description", "prompt", "ack", "project_ack",
             "instructions", "summary", "reason", "label", "question", "card", "subject"}
DRAFTS = re.compile(r"^(inbox|referrals|referral_asks|outreach)(/|$)")
# Records only a hunt run writes: a write of one on any artifact (a panel the config does not name yet) is hunt work.
RUN_DOCS = re.compile(r"^(runs|applications|lock|lanes|leads|handoffs|insights)(/|$)")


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
    if sid and not _store("sessions", _key(sid), MARK):
        _store("failed", "mark")  # is_hunt then applies every rule; a failed write here also leaves sessions unusable


def is_hunt(sid: str, transcript: str, panels: set[str] | None = None) -> bool:
    if not sid:
        return True
    if (guard_dir() / "failed" / "mark").exists() or not _store("sessions", ".probe"):
        return True  # a mark could not be saved, so a missing one proves nothing
    f = guard_dir() / "sessions" / _key(sid)
    if f.exists():
        try:
            if f.read_text(encoding="utf-8").strip() == MARK:
                return True
        except OSError:
            return True
        if not transcript:
            return True  # an older mark with nothing to check it against still counts
    if _transcript_shows_hunt(transcript, panels):
        mark(sid)
        return True
    if f.exists():
        try:
            # an older mark the transcript does not back came from talk about the plugin; a parallel step may just
            # have replaced it with a work mark, so set it aside first and look again
            aside = f.with_name(f".{f.name}.{os.getpid()}.old")
            os.replace(f, aside)
            if aside.read_text(encoding="utf-8").strip() != "1":
                os.replace(aside, f)
                return True
            aside.unlink()
        except OSError:
            return True
    return False


def _transcript_shows_hunt(path: str, panels: set[str] | None = None) -> bool:
    if not path:
        return False  # no transcript named: the host gave none, other signals decide
    try:
        p = Path(path)
        if not p.is_file() or p.stat().st_size > TRANSCRIPT_MAX:
            return True
        names = _names("skills", "*") | _names("agents", "*.md")
        with p.open(encoding="utf-8", errors="replace") as f:
            for line in f:
                if not (TRANSCRIPT_MARK.search(line) or TRANSCRIPT_NAME.search(line) or str(PLUGIN) in line
                        or HUNT_TEXT.search(line) or '"tool_use"' in line):
                    continue
                try:
                    entry = json.loads(line)
                except ValueError:  # a line it cannot read: judge it by its text, as before
                    if TRANSCRIPT_MARK.search(line) or any(n in names for n in TRANSCRIPT_NAME.findall(line)):
                        return True
                    if '"tool_use"' in line and (str(PLUGIN) in line or HUNT_TEXT.search(line)):
                        return True
                    continue
                for u in _tool_uses(entry):
                    name = str(u.get("name", ""))
                    tool_input = u.get("input") if isinstance(u.get("input"), dict) else {}
                    if _hunt_signal(name, tool_input, transcript=True) or _panel_work(name, tool_input, panels):
                        return True
                if _slash_command(entry):
                    return True
        return False
    except OSError:
        return True


def _tool_uses(obj) -> list[dict]:
    if isinstance(obj, dict):
        own = [obj] if obj.get("type") == "tool_use" else []
        return own + [u for v in obj.values() for u in _tool_uses(v)]
    if isinstance(obj, list):
        return [u for v in obj for u in _tool_uses(v)]
    return []


def _slash_command(entry) -> bool:
    """A plugin slash command the user ran, as the transcript records it, never words in a message."""
    texts = guardlib._texts(entry)
    for t in texts:
        for m in re.finditer(r"<command-name>\s*/?([\w:-]+)\s*</command-name>", t):
            if m.group(1).startswith(PREFIX) or m.group(1) in _names("skills", "*") | _names("workflows", "*.js"):
                return True
    return False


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


def _work_text(name: str, tool_input: dict) -> list[str]:
    """What a call may run or open: a talk server's calls and the talk keys of other MCP tools do not count."""
    if not name.startswith("mcp__"):
        return guardlib._texts(tool_input)
    if TALK_SERVERS.match(name):
        return []
    return [t for k, v in tool_input.items() if k not in TALK_KEYS for t in guardlib._texts(v)]


def _panel_work(name: str, tool_input: dict, panels: set[str] | None) -> bool:
    """Writing the panel (or any artifact's hunt records), or reading the panel's drafts, is hunt work."""
    slug = str(tool_input.get("slug", "") or "")
    where = str(tool_input.get("path") or tool_input.get("collection") or "")
    writes = bool(guardlib.DB_WRITE.search(name) or guardlib.DB_WRITE_FILES.search(name))
    if writes:
        paths = [where] + [str(f.get("path", "")) for f in tool_input.get("files") or [] if isinstance(f, dict)]
        return (bool(slug) and bool(panels) and _on(slug, panels)) or any(RUN_DOCS.match(p) for p in paths)
    return bool(DRAFTS.match(where)) and bool(slug) and (not panels or _on(slug, panels))


def _hunt_signal(name: str, tool_input: dict, transcript: bool = False) -> bool:
    blob = " ".join(_work_text(name, tool_input))
    if str(PLUGIN) in blob or HUNT_TEXT.search(blob):
        return True
    if name == "Skill":
        skill = str(tool_input.get("skill", "")).lstrip("/")
        return skill.startswith(PREFIX) or skill in _names("skills", "*")
    if name in ("Agent", "Task"):
        agent = str(tool_input.get("subagent_type", ""))
        return agent.startswith(PREFIX) or agent in _names("agents", "*.md")
    if transcript and not name:  # an old transcript entry with no tool name: its skill or agent field decides
        return any(str(tool_input.get(k, "")).lstrip("/").startswith(PREFIX) or
                   str(tool_input.get(k, "")).lstrip("/") in _names("skills", "*") | _names("agents", "*.md")
                   for k in ("skill", "subagent_type"))
    if name == "Workflow":
        return any(v in _names("workflows", "*.js") for v in guardlib._texts(tool_input))
    return False


def _prompt_signal(prompt: str) -> bool:
    """A slash command that starts plugin work. Words about the plugin are not work, so they do not count."""
    cmd = re.match(r"\s*/([\w:-]+)", prompt or "")
    if not cmd:
        return False
    name = cmd.group(1)
    return name.startswith(PREFIX) or name == PREFIX.rstrip(":") or \
        name in _names("skills", "*") | _names("workflows", "*.js") | _names("agents", "*.md")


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
        hunt = is_hunt(sid, str(event.get("transcript_path") or ""), panels)
    except (OSError, ValueError):  # state it cannot read: every rule applies
        return guardlib.check_tool(name, tool_input)
    slug = str(tool_input.get("slug", "") or "")
    on_panel = bool(slug) and _on(slug, panels)
    if not hunt and _panel_work(name, tool_input, panels):
        mark(sid)
        hunt = True
    mail_rules = hunt
    panel_rules = hunt or not panels or not slug or on_panel
    return guardlib.check_tool(name, tool_input, mail_rules=mail_rules, panel_rules=panel_rules)
