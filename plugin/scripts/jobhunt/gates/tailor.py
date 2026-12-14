"""tailor gate: a tailored resume or cover letter may reorder base facts, never add any."""
from __future__ import annotations

import re

from pydantic import Field

from ..common import Decision, Strict, deny


class TailorInput(Strict):
    base_resume_text: str = Field(min_length=1)
    tailored_resume_text: str = Field(min_length=1)
    base_skills: list[str] = Field(default_factory=list)
    tailored_skills: list[str] = Field(default_factory=list)
    job_skills: list[str] = Field(default_factory=list, description="skills the job asks for")
    cover_letter_text: str = ""
    pages: int = Field(1, ge=1)
    max_pages: int = Field(2, ge=1)


_NUM = re.compile(r"\d[\d,.]*%?")
_PLACEHOLDER = re.compile(r"\[[^\]]{2,40}\]|\bTODO\b|\bFILL\b|lorem ipsum", re.I)


def _numbers(text: str) -> set[str]:
    return {m.rstrip(".,") for m in _NUM.findall(text)}


def tailor_gate(i: TailorInput) -> Decision:
    """Tailoring may reorder and emphasize base facts. It may not add skills or numbers."""
    base_l = i.base_resume_text.lower()
    base_skills = {x.lower() for x in i.base_skills}
    reasons = []
    invented = [x for x in i.tailored_skills if x.lower() not in base_skills and x.lower() not in base_l]
    if invented:
        reasons.append("skills not in the base resume: " + ", ".join(invented))
    base_nums = _numbers(i.base_resume_text)
    for label, text in (("resume", i.tailored_resume_text), ("cover letter", i.cover_letter_text)):
        extra = sorted(_numbers(text) - base_nums)
        if extra:
            reasons.append(f"numbers in {label} not in the base resume: " + ", ".join(extra))
        if _PLACEHOLDER.search(text):
            reasons.append(f"{label} contains a placeholder")
    if i.pages > i.max_pages:
        reasons.append(f"{i.pages} pages exceeds the limit of {i.max_pages}")
    if reasons:
        return deny(*reasons)
    gaps = [x for x in i.job_skills if x.lower() not in base_skills and x.lower() not in base_l]
    return Decision(allow=True, reasons=["tailoring stays within the base resume"], flags=[f"gap: job asks for {g}, not in base resume, not added" for g in gaps])
