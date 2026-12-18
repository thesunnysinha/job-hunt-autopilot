"""Telegram scheduled mode: pure logic, no network.

At each run the hunt reads the taps and messages the user sent to their own bot since the last run, and after
the run it sends a summary and the drafts waiting for approval. Only the one private chat that was linked at
setup counts; everything else is ignored. Telegram never approves anything: approving stays on the panel, where
the user sees the recipient and any attachment and the guard refuses Claude writing an approval. From Telegram
the user can skip a draft, or reply NEW: with new text, which comes back as a new proposal.
"""
from __future__ import annotations

import hashlib

DRAFT_COLLECTIONS = ("inbox", "referral_asks", "outreach")
MAX_DRAFT_CHARS = 3500
MAX_TITLE_CHARS = 200
TELEGRAM_LIMIT = 4000  # Telegram allows 4096 UTF-16 units per message; keep a margin
EDIT_PREFIX = "NEW:"
HELP_TEXT = ("Commands: /status (the last run and what waits on you), /jobs (recent applications), /help.\n"
             "Drafts are approved on the panel, where you see who gets them. Here, Skip drops a draft, and a reply "
             "to a draft starting with NEW: and the full new text replaces it, for you to approve on the panel. "
             "Taps and replies are used at the next scheduled run.")


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:24]


def redact(text: str, token: str) -> str:
    out = str(text)
    if token:
        out = out.replace(token, "<token>")
        out = out.replace(token.split(":", 1)[-1], "<token>")
    return out


def pending_drafts(docs: dict) -> list[dict]:
    """Drafts the user has not decided on yet, oldest collection order kept."""
    out = []
    for coll in DRAFT_COLLECTIONS:
        for d in docs.get(coll) or []:
            text = d.get("draft")
            if d.get("draftStatus") == "proposed" and isinstance(text, str) and text.strip():
                who = d.get("fromName") or d.get("name") or d.get("company") or ""
                about = d.get("subject") or d.get("role") or ""
                out.append({"path": f"{coll}/{d['id']}", "draft": text, "title": " - ".join(x for x in (who, about) if x),
                            "channel": d.get("channel") or ("email" if coll == "inbox" else "")})
    return out


def tg_len(text: str) -> int:
    """Length as Telegram counts it (UTF-16 code units)."""
    return len(text.encode("utf-16-le")) // 2


def draft_message(p: dict) -> tuple[str, dict]:
    h = text_hash(p["draft"])
    kind = {"inbox": "Reply", "referral_asks": "Referral ask", "outreach": "Outreach message"}[p["path"].split("/")[0]]
    title = (p.get("title") or "")[:MAX_TITLE_CHARS]
    head = f"{kind}{': ' + title if title else ''}\nApprove it on the panel, where you see who gets it."
    body = p["draft"]
    note = "\n[cut: too long for Telegram, read it on the panel]"
    room = TELEGRAM_LIMIT - tg_len(head) - 2
    if tg_len(body) > room:
        while body and tg_len(body) > room - tg_len(note):
            body = body[:-50]
        body += note
    return f"{head}\n\n{body}", {"inline_keyboard": [[{"text": "Skip", "callback_data": "s:" + h}]]}


def _current(docs: dict, path: str) -> dict | None:
    coll, _, doc_id = path.partition("/")
    for d in docs.get(coll) or []:
        if d.get("id") == doc_id:
            return d
    return None


def _from_linked_chat(chat: dict, sender: dict, chat_id: int) -> bool:
    return chat.get("type") == "private" and chat.get("id") == chat_id and sender.get("id") == chat_id


def read_updates(updates: list[dict], chat_id: int, sent: dict, docs: dict) -> dict:
    """Turn Telegram updates into decisions and command replies. `sent` maps message ids (as strings) to the
    draft path and text hash shown in that message. Only the last decision per draft counts, so a change of
    mind between runs wins."""
    out: dict = {"decisions": [], "replies": [], "callbacks": [], "notes": [], "offset": None, "ignored": 0}
    latest: dict = {}
    for u in updates:
        out["offset"] = max(out["offset"] or 0, int(u.get("update_id", 0)) + 1)
        cb, msg = u.get("callback_query"), u.get("message")
        if cb:
            m = cb.get("message") or {}
            if not _from_linked_chat(m.get("chat") or {}, cb.get("from") or {}, chat_id):
                out["ignored"] += 1
                continue
            action, _, h = str(cb.get("data", "")).partition(":")
            shown = sent.get(str(m.get("message_id")))
            doc = _current(docs, shown["path"]) if shown else None
            if not shown or shown.get("hash") != h or action != "s":
                out["callbacks"].append({"id": cb.get("id"), "text": "Not used: this message is not a current draft."})
                out["ignored"] += 1
                continue
            if not doc or doc.get("draftStatus") != "proposed" or text_hash(doc.get("draft") or "") != h:
                out["callbacks"].append({"id": cb.get("id"), "text": "Not used: the draft changed or was already decided."})
                out["notes"].append(f"{shown['path']}: the draft changed or was already decided, so the tap was not used")
                continue
            out["callbacks"].append({"id": cb.get("id"), "text": "Received. The next run skips it."})
            latest[shown["path"]] = {"path": shown["path"], "op": "skip", "draft": doc["draft"]}
            continue
        if not msg:
            out["ignored"] += 1
            continue
        if not _from_linked_chat(msg.get("chat") or {}, msg.get("from") or {}, chat_id):
            out["ignored"] += 1
            continue
        text = str(msg.get("text") or "").strip()
        reply_to = (msg.get("reply_to_message") or {}).get("message_id")
        if reply_to is not None and str(reply_to) in sent and text[:len(EDIT_PREFIX)].upper() == EDIT_PREFIX:
            shown = sent[str(reply_to)]
            doc = _current(docs, shown["path"])
            new_text = text[len(EDIT_PREFIX):].strip()
            if doc and doc.get("draftStatus") == "proposed" and new_text \
                    and text_hash(doc.get("draft") or "") == shown.get("hash"):
                # A new proposal, not an approval: it waits on the panel like any other draft.
                latest[shown["path"]] = {"path": shown["path"], "op": "replace", "draft": new_text,
                                         "was": doc["draft"]}
            else:
                out["notes"].append(f"{shown['path']}: that message is not the current draft, so the new text was not used")
            continue
        if reply_to is not None and str(reply_to) in sent and not text.startswith("/"):
            out["replies"].append({"command": "help", "text": "To change a draft, reply to it starting with NEW: "
                                                             "and the full new text. " + HELP_TEXT})
            continue
        cmd = text.split()[0].lstrip("/").split("@")[0].lower() if text.startswith("/") else "help"
        if cmd == "status":
            out["replies"].append({"command": "status", "text": status_text(docs)})
        elif cmd == "jobs":
            out["replies"].append({"command": "jobs", "text": jobs_text(docs)})
        else:
            out["replies"].append({"command": "help", "text": HELP_TEXT})
    out["decisions"] = list(latest.values())
    return out


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def status_text(docs: dict) -> str:
    runs = docs.get("runs") or []
    last = runs[0] if runs else None
    lines = []
    if last:
        lines.append(f"Last run: {last.get('status', 'unknown')}, {last.get('applied', 0)} applied, "
                     f"{last.get('toSubmit', 0)} for you to submit, {last.get('blocked', 0)} blocked.")
    else:
        lines.append("No run recorded yet.")
    drafts = pending_drafts(docs)
    replies = sum(1 for d in drafts if d["path"].startswith("inbox/"))
    others = len(drafts) - replies
    wait = [_plural(replies, "drafted reply") if replies else "", _plural(others, "drafted message") if others else ""]
    wait = [w for w in wait if w]
    lines.append("Waiting on you: " + (" and ".join(wait) if wait else "no drafts") + ". The panel's Your turn has the rest.")
    return "\n".join(lines)


LABEL = {"applied": "applied", "to_submit": "you submit", "blocked": "blocked", "failed": "failed", "skipped": "skipped",
         "review": "for you to apply"}


def jobs_text(docs: dict, limit: int = 10) -> str:
    apps = docs.get("applications") or []
    if not apps:
        return "No applications yet."
    rows = [f"- {a.get('company', '?')}, {a.get('role', '?')}: {LABEL.get(a.get('status'), a.get('status', '?'))}" for a in apps[:limit]]
    more = f"\n{len(apps) - limit} more on the panel." if len(apps) > limit else ""
    return "Recent applications:\n" + "\n".join(rows) + more
