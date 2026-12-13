"""Dates written in a job posting that make it impossible to apply: a walk-in or drive that has passed, an apply-by
date that has passed, or a join-by date the user's notice period cannot meet. Only dates the text states are read."""
from __future__ import annotations

import re
from datetime import date, timedelta

MONTHS = {m: i + 1 for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
_M = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
_D = r"(\d{1,2})(?:st|nd|rd|th)?"
_Y = r"(?:,?\s*(\d{4}))?"
DATE = re.compile(
    rf"\b{_D}\s*(?:of\s+)?{_M}{_Y}\b|\b{_M}\s+{_D}{_Y}\b|\b(\d{{4}})-(\d{{2}})-(\d{{2}})\b|\b(\d{{1,2}})[/.](\d{{1,2}})[/.](\d{{4}})\b", re.I)
EVENT = re.compile(r"\b(walk[- ]?in|walkin|hiring drive|recruitment drive|interview drive|virtual drive|drive date|drive on|hiring event|"
                   r"interview date|face[- ]to[- ]face interview|f2f interview)\b", re.I)
APPLY_BY = re.compile(r"\b(apply by|last date(?: to apply)?|applications? (?:close|closing)|closing date|deadline)\b", re.I)
JOIN_BY = re.compile(r"\b(join(?:ing)? (?:by|before|on or before)|joining date|must join|start date)\b", re.I)


def _mk(y: int | None, m: int, d: int, today: date) -> date | None:
    try:
        x = date(y or today.year, m, d)
    except ValueError:
        return None
    if y is None and x < today - timedelta(days=60):
        x = date(x.year + 1, m, d)
    return x


def _parse(mt: re.Match, today: date) -> date | None:
    g = mt.groups()
    if g[0]:
        return _mk(int(g[2]) if g[2] else None, MONTHS[g[1][:3].lower()], int(g[0]), today)
    if g[3]:
        return _mk(int(g[5]) if g[5] else None, MONTHS[g[3][:3].lower()], int(g[4]), today)
    if g[6]:
        return _mk(int(g[6]), int(g[7]), int(g[8]), today)
    if g[9]:
        return _mk(int(g[11]), int(g[10]), int(g[9]), today)  # dd/mm/yyyy, as Indian postings write it
    return None


def _near(text: str, cue: re.Pattern, today: date) -> list[date]:
    out = []
    for c in cue.finditer(text):
        window = text[c.start(): c.end() + 60]
        for mt in DATE.finditer(window):
            d = _parse(mt, today)
            if d:
                out.append(d)
                break
    return out


def blocking_date(text: str, today: date, notice_days: int | None = None) -> str | None:
    """A reason the posting cannot be applied to because of a date it states, or None."""
    if not text:
        return None
    ev = _near(text, EVENT, today)
    if ev and max(ev) < today:
        return f"the walk-in or drive date {max(ev).isoformat()} has passed"
    ap = _near(text, APPLY_BY, today)
    if ap and max(ap) < today:
        return f"applications closed on {max(ap).isoformat()}"
    jb = _near(text, JOIN_BY, today)
    if jb and notice_days is not None and max(jb) < today + timedelta(days=notice_days):
        return f"joining is needed by {max(jb).isoformat()} and your notice period is {notice_days} days"
    return None
