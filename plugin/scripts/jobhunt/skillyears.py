"""One rule for years in a named skill, shared by the answer bank and the answer gate (no pydantic here).

A skill's years never go above total work experience. AI, ML and LLM skills also never go above the profile's
AI experience (panel field aiExp), and take it when the user stated no years for that skill. Any other skill the
user never stated gets no years, so the question goes to the user instead of a guess."""
from __future__ import annotations

AI_SKILLS = frozenset({"ai", "ml", "llm", "genai", "ai agents", "rag", "nlp", "deep learning"})


def skill_cap(skill: str | None, stated: float | None, total: float | None, ai_exp: float | None = None) -> float | None:
    """Years to answer for one skill, or None when there is nothing to answer from."""
    s = (skill or "").strip().lower()
    if not s:
        return None
    if s in AI_SKILLS and ai_exp is not None:
        years = ai_exp if stated is None else min(stated, ai_exp)
    elif stated is None:
        return None
    else:
        years = stated
    return years if total is None else min(years, total)
