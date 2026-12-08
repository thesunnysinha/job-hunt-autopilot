"""Shared base model and the Decision every gate returns."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    """Rejects unknown keys so a typo in an input is an error, not a silent allow."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Decision(Strict):
    allow: bool
    reasons: list[str] = Field(default_factory=list)
    flags: list[str] = Field(default_factory=list)


def deny(*reasons: str) -> Decision:
    return Decision(allow=False, reasons=list(reasons))
