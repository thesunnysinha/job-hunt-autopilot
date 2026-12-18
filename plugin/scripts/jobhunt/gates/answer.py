"""answer gate: may this value be typed into a screening question."""
from __future__ import annotations

import math
import re
from typing import Literal

from pydantic import Field

from ..common import Decision, Strict, deny
from ..models import Profile
from ..skillyears import AI_SKILLS, AI_TOOLS, canon_skill, clean_skill, skill_cap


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
    if a.kind == "years" and a.topic == "total_exp" and clean_skill(a.skill):
        return deny(f"the question asks about {a.skill}: answer with that skill's years, never total experience")
    if a.kind == "years" and a.whole_number and not a.options:
        # Rounding is monotonic, so a skill rounded by the saved rule never passes total (or AI) experience rounded the same way.
        base = p.total_exp if a.topic == "total_exp" else _skill_years(p, a.skill)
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
        return _match(a, float(p.notice_days), "notice period", flags, rule=p.notice_rule, days=True)
    if a.kind == "years" and a.options and a.topic == "total_exp":
        return _match(a, p.total_exp, "total experience", flags)
    if a.kind == "years" and (a.topic == "skill" or (a.topic == "other" and clean_skill(a.skill))):
        known = _skill_years(p, a.skill)
        if known is None:
            return deny(f"no stated years for {a.skill or 'this skill'}: ask the user")
        if a.options:
            return _match(a, known, f"{a.skill} years", flags, rule="shorter")
        n = _num(a.value)
        if n is None:
            return deny("years answer must be a number")
        if n > known:
            return deny(f"{n:g} years exceeds {known:g} for {a.skill} (skill years never go above total experience {p.total_exp:g}{_ai_note(p, a.skill)})")
        return Decision(allow=True, reasons=["within profile limits"], flags=flags)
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
        return Decision(allow=True, reasons=["within profile limits"], flags=flags)
    if a.source == "estimate":
        flags.append("report this answer to the user as an estimate")
    return Decision(allow=True, reasons=["no profile conflict"], flags=flags)


def _skill_years(p: Profile, skill: str | None) -> float | None:
    s = clean_skill(skill)
    stated = {canon_skill(k): v for k, v in p.skill_years.items()}.get(s)  # later keys win, as in the answer bank
    return skill_cap(s, stated, p.total_exp, p.ai_exp)


def _ai_note(p: Profile, skill: str | None) -> str:
    return f" or AI experience {p.ai_exp:g}" if clean_skill(skill) in AI_SKILLS | AI_TOOLS and p.ai_exp is not None else ""


_RANGE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:-|to)\s*(\d+(?:\.\d+)?)")
_ONE = re.compile(r"\d+(?:\.\d+)?")


def _unit(o: str) -> float:
    """Days per unit for a notice option: '2 Months' is 60 days, '3 weeks' is 21."""
    if "month" in o:
        return 30.0
    if "week" in o:
        return 7.0
    return 1.0


def _span(option: str, days: bool = False) -> tuple[float, float] | None:
    """'21 - 24 LPA' -> (21, 24); '60 Days' -> (60, 60); 'Immediate' -> (0, 0); 'More than 150' -> (150, inf).

    With days=True, month and week options are converted to days ('1 Month' -> (30, 30))."""
    o = option.lower()
    if "immediate" in o:
        return (0.0, 0.0)
    f = _unit(o) if days else 1.0
    m = _RANGE.search(o)
    if m:
        return (float(m.group(1)) * f, float(m.group(2)) * f)
    n = _ONE.search(o)
    if not n:
        return None
    x = float(n.group()) * f
    if "less than" in o or "below" in o or "under" in o or "or less" in o:
        return (0.0, x)
    if "more than" in o or "above" in o or "+" in o or "or more" in o:
        return (x, math.inf)
    return (x, x)


def _pick(options: list[str], expected: float, rule: str | None = None, days: bool = False) -> tuple[str, bool, str] | None:
    """The option that contains the stated value; otherwise follow the rule.

    rule None or 'longer': the smallest option above (never understate); 'shorter': the largest option below;
    'nearest': the closest option, the longer one on a tie; 'ask': no pick."""
    spans = [(o, _span(o, days)) for o in options]
    spans = [(o, sp) for o, sp in spans if sp is not None]
    inside = [o for o, (lo, hi) in spans if lo <= expected <= hi]
    if inside:
        return inside[0], True, "exact"
    above = sorted(((lo, o) for o, (lo, hi) in spans if lo >= expected))
    below = sorted(((hi, o) for o, (lo, hi) in spans if hi <= expected), reverse=True)
    if rule == "ask":
        return None
    if rule == "shorter":
        return (below[0][1], False, "the next option down") if below else None
    if rule == "nearest":
        cands = [(lo - expected, 0, o) for lo, o in above[:1]] + [(expected - hi, 1, o) for hi, o in below[:1]]
        if not cands:
            return None
        _, side, o = min(cands)
        return o, False, "the nearest option"
    return (above[0][1], False, "the next option up") if above else None


def _match(a: AnswerProposal, expected: float, label: str, flags: list[str], rule: str | None = None, days: bool = False) -> Decision:
    if a.options:
        best = _pick(a.options, expected, rule, days)
        if best is None:
            if rule == "ask":
                return deny(f"{label} {expected} is not offered and the rule says ask: ask the user and save the answer")
            return deny(f"no option fits {label} {expected}: ask the user")
        choice, exact, how = best
        if str(a.value).strip() != choice:
            return deny(f"{label} {expected} must be answered as '{choice}'")
        if not exact:
            flags = flags + [f"{label} {expected} not offered; chose {how}, '{choice}'"]
            if days and rule is None:
                flags.append("no notice option rule set: the panel setting noticeOptionRule decides this")
        return Decision(allow=True, reasons=[f"option matches profile {label}"], flags=flags)
    n = _num(a.value)
    if n is None or abs(n - expected) > 1e-9:
        return deny(f"{label} must be {expected}")
    return Decision(allow=True, reasons=[f"matches profile {label}"], flags=flags)
