"""memory gate: what may be appended to the panel memory (lessons about sites and runs, never personal secrets)."""
from __future__ import annotations

import re

from pydantic import Field

from ..common import Decision, Strict, deny

CAP = 8000
_DATED = re.compile(r"^- \d{4}-\d{2}-\d{2}: \S")


class MemoryInput(Strict):
    entry: str = Field(min_length=1, max_length=2000, description="one line: '- YYYY-MM-DD: lesson'")
    current_size: int = Field(ge=0, description="characters already in memory")


def memory_gate(i: MemoryInput) -> Decision:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    import guardlib

    e = i.entry.strip()
    if "\n" in e:
        return deny("one line per entry")
    if not _DATED.match(e):
        return deny("entry must look like '- YYYY-MM-DD: lesson'")
    if len(e) > 280:
        return deny("entry over 280 characters: keep one lesson per line")
    r = guardlib.memory_reason(e)
    if r:
        return deny(r)
    if i.current_size + len(e) > CAP:
        return deny(f"memory would pass {CAP} characters: consolidate older lines first")
    return Decision(allow=True, reasons=["memory entry ok"])
