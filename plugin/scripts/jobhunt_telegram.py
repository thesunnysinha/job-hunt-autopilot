#!/usr/bin/env python3
"""Telegram scheduled mode for the job hunt. Stdlib only.

  jobhunt_telegram.py setup                  run by the user in a terminal: stores the bot token and links the chat
  jobhunt_telegram.py status                 {"configured", "chatLinked", "bot", "folder", "setupCommand"}, no network; the panel shows it
  jobhunt_telegram.py poll --docs F          at the start of a run: read taps and commands since the last run
  jobhunt_telegram.py notify --docs F [--summary TEXT]   at the end of a run: send the summary and new drafts

The token and chat id live in a private file on this computer (JOBHUNT_TELEGRAM_DIR, default
~/.claude/job-hunt-autopilot/telegram), never in the panel, and are never printed. Off until setup is done.
F is a temporary JSON file with the panel docs the run read (inbox, referral_asks, outreach, applications,
runs). It holds mail excerpts, so the script deletes it once read.
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import secrets
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from jobhunt import telegram as tg  # noqa: E402

API = "https://api.telegram.org/bot{token}/{method}"


def tg_dir() -> Path:
    base = os.environ.get("JOBHUNT_TELEGRAM_DIR")
    return Path(base) if base else Path.home() / ".claude" / "job-hunt-autopilot" / "telegram"


def config_path() -> Path:
    return tg_dir() / "config.json"


def _write_private(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(data, f)
    os.replace(tmp, path)
    os.chmod(path, 0o600)


def _read(path: Path) -> dict:
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def save_config(cfg: dict) -> None:
    _write_private(config_path(), cfg)


def load_config() -> dict:
    cfg = _read(config_path())
    return cfg if cfg.get("token") and isinstance(cfg.get("chatId"), int) else {}


def save_state(state: dict) -> None:
    _write_private(tg_dir() / "state.json", state)


def load_state() -> dict:
    s = _read(tg_dir() / "state.json")
    return {"offset": int(s.get("offset") or 0), "sent": dict(s.get("sent") or {})}


def api(token: str, method: str, payload: dict):
    wait = int(payload.get("timeout") or 0) + 15  # longer than any long poll, so an empty wait is not an error
    req = urllib.request.Request(API.format(token=token, method=method), data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=wait) as r:
            body = json.loads(r.read().decode())
    except (urllib.error.URLError, ValueError, OSError) as e:
        raise RuntimeError(tg.redact(f"Telegram {method} failed: {e}", token)) from None
    if not body.get("ok"):
        raise RuntimeError(tg.redact(f"Telegram {method} refused: {body.get('description', '')}", token))
    return body.get("result")


def _docs(path) -> dict:
    p = Path(path)
    try:
        return json.loads(p.read_text())
    finally:
        p.unlink(missing_ok=True)


def poll(docs_path) -> dict:
    cfg = load_config()
    docs = _docs(docs_path)
    if not cfg:
        return {"configured": False}
    token, chat = cfg["token"], cfg["chatId"]
    state = load_state()
    updates = api(token, "getUpdates", {"offset": state["offset"] or 1, "timeout": 0}) or []
    out = tg.read_updates(updates, chat, state["sent"], docs)
    for cb in out["callbacks"]:
        try:
            api(token, "answerCallbackQuery", {"callback_query_id": cb["id"], "text": cb["text"]})
        except RuntimeError:
            pass  # an old tap can no longer be answered; the decision still counts
    for r in out["replies"]:
        api(token, "sendMessage", {"chat_id": chat, "text": r["text"]})
    if out["offset"]:
        state["offset"] = out["offset"]
    save_state(state)
    _name_the_bot(cfg)
    return {"configured": True, "decisions": out["decisions"], "notes": out["notes"],
            "answered": [r["command"] for r in out["replies"]], "ignored": out["ignored"]}


def _name_the_bot(cfg: dict) -> None:
    """Links made before the bot's name was saved get it once, so the panel can show it. Never fails a run."""
    if cfg.get("bot"):
        return
    try:
        me = api(cfg["token"], "getMe", {})
    except RuntimeError:
        return
    if isinstance(me, dict) and me.get("username"):
        save_config({**cfg, "bot": str(me["username"])})


def notify(docs_path, summary: str | None) -> dict:
    cfg = load_config()
    docs = _docs(docs_path)
    if not cfg:
        return {"configured": False}
    token, chat = cfg["token"], cfg["chatId"]
    state = load_state()
    shown = {(v["path"], v["hash"]) for v in state["sent"].values()}
    count = 0
    if summary:
        api(token, "sendMessage", {"chat_id": chat, "text": summary})
        count += 1
    for p in tg.pending_drafts(docs):
        h = tg.text_hash(p["draft"])
        if (p["path"], h) in shown:
            continue
        text, markup = tg.draft_message(p)
        res = api(token, "sendMessage", {"chat_id": chat, "text": text, "reply_markup": markup})
        state["sent"][str(res["message_id"])] = {"path": p["path"], "hash": h, "at": int(time.time())}
        state["sent"] = dict(sorted(state["sent"].items(), key=lambda kv: kv[1].get("at", 0))[-200:])
        save_state(state)  # after each send, so a later failure does not resend this one
        count += 1
    return {"configured": True, "sent": count}


def setup() -> dict:
    """Run by the user in a terminal. Links only the chat that sends /start with the one-time code shown here."""
    print("Paste the token BotFather gave you (it is not shown while you type):", file=sys.stderr)
    token = getpass.getpass("Token: ").strip()
    me = api(token, "getMe", {})
    old = api(token, "getUpdates", {"offset": -1, "timeout": 0}) or []  # drop anything sent before setup
    offset = old[-1]["update_id"] + 1 if old else 0
    code = secrets.token_hex(3)
    print(f"Open @{me.get('username') or 'your bot'} in Telegram and send:  /start {code}\nWaiting up to 3 minutes...", file=sys.stderr)
    deadline = time.time() + 180
    while time.time() < deadline:
        for u in api(token, "getUpdates", {"offset": offset, "timeout": 20}) or []:
            offset = u["update_id"] + 1
            m = u.get("message") or {}
            chat, sender = m.get("chat") or {}, m.get("from") or {}
            if chat.get("type") != "private" or chat.get("id") != sender.get("id"):
                continue
            if str(m.get("text", "")).split()[1:2] != [code]:
                continue
            name = " ".join(x for x in (sender.get("first_name"), sender.get("last_name")) if x)
            answer = input(f"Link the chat of {name or 'this account'} (@{sender.get('username', '?')})? [y/N] ")
            if answer.strip().lower() != "y":
                return {"configured": False, "error": "not linked; run setup again"}
            save_config({"token": token, "chatId": chat["id"], "bot": str(me.get("username") or "")})
            save_state({"offset": offset, "sent": {}})
            api(token, "sendMessage", {"chat_id": chat["id"], "text": "Linked. " + tg.HELP_TEXT})
            return {"configured": True, "chatLinked": True}
    return {"configured": False, "error": "no /start with the code arrived; run setup again"}


def status() -> dict:
    """What the panel may show: linked or not and the bot's public username. Never the token."""
    cfg = load_config()
    cmd = f'python3 "{Path(__file__).resolve()}" setup'
    if os.environ.get("JOBHUNT_TELEGRAM_DIR"):  # setup must write where runs read
        cmd = f'JOBHUNT_TELEGRAM_DIR="{tg_dir()}" ' + cmd
    return {"configured": bool(cfg), "chatLinked": bool(cfg.get("chatId")), "bot": str(cfg.get("bot") or ""),
            "folder": str(tg_dir()), "setupCommand": cmd}


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("setup")
    sub.add_parser("status")
    p = sub.add_parser("poll")
    p.add_argument("--docs", required=True)
    n = sub.add_parser("notify")
    n.add_argument("--docs", required=True)
    n.add_argument("--summary")
    a = ap.parse_args()
    try:
        if a.cmd == "setup":
            out = setup()
        elif a.cmd == "status":
            out = status()
        elif a.cmd == "poll":
            out = poll(a.docs)
        else:
            out = notify(a.docs, a.summary)
    except RuntimeError as e:
        out = {"error": str(e)}
    print(json.dumps(out))
    return 0 if "error" not in out else 1


if __name__ == "__main__":
    sys.exit(main())
