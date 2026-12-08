"""transition gate: legal application status changes."""
from __future__ import annotations

from typing import Literal

from ..common import Decision, Strict, deny


Status = Literal["applied", "blocked", "failed", "skipped", "resolved"]
TRANSITIONS: dict[str, set[str]] = {
    "new": {"applied", "blocked", "failed", "skipped"},
    "blocked": {"resolved", "applied", "failed"},
    "failed": {"resolved", "applied"},
    "skipped": {"applied"},
    "applied": set(),
    "resolved": {"applied"},
}


class TransitionInput(Strict):
    current: Literal["new", "applied", "blocked", "failed", "skipped", "resolved"]
    new: Status
    reason: str = ""


def transition_gate(i: TransitionInput) -> Decision:
    if i.new not in TRANSITIONS[i.current]:
        return deny(f"{i.current} -> {i.new} is not allowed")
    if i.new in {"blocked", "failed", "skipped"} and not i.reason:
        return deny(f"{i.new} needs a reason")
    return Decision(allow=True, reasons=["transition allowed"])
