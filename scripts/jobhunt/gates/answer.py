"""answer gate: may this value be typed into a screening question."""
from __future__ import annotations

import math
import re
from typing import Literal

from pydantic import Field

from ..common import Decision, Strict, deny
from ..models import Profile


class AnswerProposal(Strict):
    question: str = Field(min_length=1)
    kind: Literal["years", "money", "notice", "choice", "text"]
    topic: Literal["total_exp", "skill", "ctc_current", "ctc_expected", "notice", "other"] = "other"
    skill: str | None = None
    value: str | float
    source: Literal["stated", "estimate"]
    fact_key: str | None = Field(default=None, description="profile.facts key a stated choice or text answer comes from")
    whole_number: bool = Field(default=False, description="the form accepts only a whole number of years")
    options: list[str] | None = Field(
        default=None, description="dropdown choices shown by the form; value must then be one of them"
    )


class AnswerInput(Strict):
    profile: Profile
    proposal: AnswerProposal


def _num(v: str | float) -> float | None:
    try:
        return float(str(v).lower().replace("lpa", "").strip())
    except ValueError:
        return None


def _round(x: float, how: str) -> float | None:
    if x == int(x):
        return float(int(x))
    return {"nearest": float(math.floor(x + 0.5)), "up": float(math.ceil(x)), "down": float(math.floor(x))}.get(how)


def answer_gate(i: AnswerInput) -> Decision:
    p, a = i.profile, i.proposal
    flags = ["estimate"] if a.source == "estimate" else []
    if a.kind == "years" and a.whole_number and not a.options:
        base = p.total_exp if a.topic == "total_exp" else p.skill_years.get((a.skill or "").lower(), p.total_exp if a.source == "estimate" else None)
        if base is None:
            return deny("no stated years for this skill: ask the user once")
        want = _round(base, p.year_rounding)
        if want is None:
            return deny(f"form needs a whole number but {base} has decimals and no rounding rule is saved: ask the user once (nearest, up or down) and save yearRounding")
        n = _num(a.value)
        if n is None or n != want:
            return deny(f"whole-number answer must be {want:g} under the saved rounding rule '{p.year_rounding}'")
        if want > math.ceil(p.total_exp):
            return deny(f"{want:g} years exceeds total experience {p.total_exp}")
        return Decision(allow=True, reasons=[f"{base} rounded {p.year_rounding} to {want:g}"], flags=flags + ([f"rounded from {base}"] if base != want else []))
    if a.topic == "ctc_current":
        if p.ctc_current is None:
            return deny("current CTC is unknown: ask the user")
        return _match(a, p.ctc_current, "current CTC", flags)
    if a.topic == "ctc_expected":
        if p.ctc_expected is None:
            return deny("expected CTC is unknown: ask the user")
        return _match(a, p.ctc_expected, "expected CTC", flags)
    if a.topic == "notice":
        if p.notice_days is None:
            return deny("notice period is unknown: ask the user")
        return _match(a, float(p.notice_days), "notice period", flags)
    if a.kind == "years" and a.options and a.topic == "total_exp":
        return _match(a, p.total_exp, "total experience", flags)
    if a.kind == "choice" and a.options and str(a.value).strip() not in a.options:
        return deny("value is not one of the offered options")
    if a.kind == "choice" and a.source == "estimate":
        return deny("a yes/no or choice answer commits the user: ask instead of estimating")
    if a.kind in ("choice", "text") and a.source == "stated":
        if not a.fact_key or a.fact_key not in p.facts:
            return deny(f"no stated fact '{a.fact_key or ''}' backs this answer: ask the user")
        if a.kind == "choice" and str(a.value).strip().lower() != p.facts[a.fact_key].strip().lower():
            return deny(f"stated fact '{a.fact_key}' is '{p.facts[a.fact_key]}', not '{a.value}'")
    if a.kind == "years":
        n = _num(a.value)
        if n is None:
            return deny("years answer must be a number")
        if a.topic == "total_exp" and n != p.total_exp:
            return deny(f"total experience is {p.total_exp}, not {n}")
        if n > p.total_exp:
            return deny(f"{n} years exceeds total experience {p.total_exp}")
        if a.topic == "skill":
            known = p.skill_years.get((a.skill or "").lower())
            if known is None and a.source == "stated":
                return deny("no stated years for this skill: mark it as an estimate or ask")
            if known is not None and n > known:
                return deny(f"{n} years exceeds stated {known} for {a.skill}")
        return Decision(allow=True, reasons=["within profile limits"], flags=flags)
    if a.source == "estimate":
        flags.append("report this answer to the user as an estimate")
    return Decision(allow=True, reasons=["no profile conflict"], flags=flags)


_RANGE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:-|to)\s*(\d+(?:\.\d+)?)")
_ONE = re.compile(r"\d+(?:\.\d+)?")


def _span(option: str) -> tuple[float, float] | None:
    """'21 - 24 LPA' -> (21, 24); '60 Days' -> (60, 60); 'Immediate' -> (0, 0); 'More than 150' -> (150, inf)."""
    o = option.lower()
    if "immediate" in o:
        return (0.0, 0.0)
    m = _RANGE.search(o)
    if m:
        return (float(m.group(1)), float(m.group(2)))
    n = _ONE.search(o)
    if not n:
        return None
    x = float(n.group())
    if "less than" in o or "below" in o or "under" in o:
        return (0.0, x)
    if "more than" in o or "above" in o or "+" in o:
        return (x, math.inf)
    return (x, x)


def _pick(options: list[str], expected: float) -> tuple[str, bool] | None:
    """The option that contains the stated value; else the smallest option above it (never understate)."""
    spans = [(o, _span(o)) for o in options]
    spans = [(o, sp) for o, sp in spans if sp is not None]
    inside = [o for o, (lo, hi) in spans if lo <= expected <= hi]
    if inside:
        return inside[0], True
    above = sorted(((lo, o) for o, (lo, hi) in spans if lo >= expected))
    return (above[0][1], False) if above else None


def _match(a: AnswerProposal, expected: float, label: str, flags: list[str]) -> Decision:
    if a.options:
        best = _pick(a.options, expected)
        if best is None:
            return deny(f"no option fits {label} {expected}: ask the user")
        choice, exact = best
        if str(a.value).strip() != choice:
            return deny(f"{label} {expected} must be answered as '{choice}'")
        if not exact:
            flags = flags + [f"{label} {expected} not offered; chose the next option up, '{choice}'"]
        return Decision(allow=True, reasons=[f"option matches profile {label}"], flags=flags)
    n = _num(a.value)
    if n is None or abs(n - expected) > 1e-9:
        return deny(f"{label} must be {expected}")
    return Decision(allow=True, reasons=[f"matches profile {label}"], flags=flags)
