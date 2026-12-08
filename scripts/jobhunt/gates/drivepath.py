"""drivepath gate: Drive folder and file names (Root / Company / Role)."""
from __future__ import annotations

import re

from pydantic import Field

from ..common import Decision, Strict, deny


class PathInput(Strict):
    root: str = "Job Hunt"
    company: str
    role: str
    candidate: str = Field(min_length=1)


def _clean(name: str, limit: int = 60) -> str:
    out = "".join(c if (c.isalnum() or c in " ._-") else " " for c in name)
    return re.sub(r"\s+", " ", out).strip(" .")[:limit].strip()


def drivepath_gate(i: PathInput) -> Decision:
    """Builds Drive folder and file names: root / Company / Role / files."""
    company, role, who, root = _clean(i.company), _clean(i.role), _clean(i.candidate), _clean(i.root)
    if not (company and role and who and root):
        return deny("company, role, candidate and root must contain letters or digits")
    return Decision(allow=True, reasons=["path built"], flags=[
        f"folder={root}/{company}/{role}",
        f"resume=Resume - {who}",
        f"cover_letter=Cover Letter - {who}",
    ])
