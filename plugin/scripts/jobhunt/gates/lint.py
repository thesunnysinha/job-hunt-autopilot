"""lint gate: deterministic style checks behind the humanize-text skill."""
from __future__ import annotations

import re

from pydantic import Field

from ..common import Decision, Strict, deny


STOCK = ["delve", "leverage", "tapestry", "testament", "seamless", "synergy", "spearhead", "cutting-edge", "world-class",
         "game-changing", "results-driven", "passionate", "proven track record", "fast-paced world", "realm", "robust"]
_CONTRAST = re.compile(r"\bnot (?:just|only|merely)\b[^.]{0,60}\bbut\b|\bit'?s not (?:about )?[^.]{1,50}[,;]\s*it'?s\b", re.I)


class LintInput(Strict):
    text: str = Field(min_length=1)


def lint_gate(i: LintInput) -> Decision:
    """Deterministic style check that backs the humanize-text skill. Dashes and contrast frames deny."""
    reasons = []
    if "\u2014" in i.text or "\u2013" in i.text:
        reasons.append("contains an em or en dash")
    if _CONTRAST.search(i.text):
        reasons.append("uses a not-X-but-Y contrast frame")
    if reasons:
        return deny(*reasons)
    low = i.text.lower()
    return Decision(allow=True, reasons=["style checks passed"], flags=[f"stock word: {w}" for w in STOCK if w in low])
