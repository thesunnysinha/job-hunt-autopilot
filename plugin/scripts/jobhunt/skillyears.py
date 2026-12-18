"""One rule for years in a named skill, shared by the answer bank and the answer gate (no pydantic here).

A skill's years never go above total work experience. AI, ML and LLM work areas take the profile's AI experience
(panel field aiExp) when the user stated no years for them, and AI areas and tools never go above it. Any other
skill the user never stated gets no years, so the question goes to the user instead of a guess."""
from __future__ import annotations

import re

SKILL_ALIASES = {
    "python programming": "python", "python development": "python", "core python": "python",
    "generative ai": "genai", "gen ai": "genai", "gen-ai": "genai", "llms": "llm", "large language models": "llm",
    "large language model": "llm", "machine learning": "ml", "artificial intelligence": "ai", "amazon web services": "aws",
    "react.js": "react", "reactjs": "react", "node.js": "node", "nodejs": "node", "k8s": "kubernetes", "postgres": "postgresql",
    "retrieval augmented generation": "rag", "retrieval-augmented generation": "rag", "fast api": "fastapi",
    "agentic ai": "ai agents", "agents": "ai agents", "ai agent": "ai agents", "llm agents": "ai agents",
    "ai/ml": "ai", "ai ml": "ai", "ai & ml": "ai", "ai and ml": "ai", "aiml": "ai", "ai/ml/llm": "ai",
    "natural language processing": "nlp", "huggingface": "hugging face", "sklearn": "scikit-learn", "scikit learn": "scikit-learn",
}
# Work areas the AI experience field speaks for: they take aiExp when no years were stated for them.
AI_SKILLS = frozenset({"ai", "ml", "llm", "genai", "ai agents", "rag", "nlp", "deep learning", "computer vision", "mlops", "llmops"})
# AI tools: capped at aiExp, but never given years the user did not state.
AI_TOOLS = frozenset({"langchain", "langgraph", "llamaindex", "crewai", "autogen", "pytorch", "tensorflow", "keras",
                      "hugging face", "transformers", "scikit-learn", "prompt engineering", "fine-tuning", "vector databases"})


def canon_skill(s: str | None) -> str:
    s = re.sub(r"\s+", " ", str(s or "").strip().lower().strip(".:*?"))
    s = re.sub(r"^(the|a|an)\s+", "", s)
    s = re.sub(r"\s+(technologies|technology|framework|language|stack)$", "", s)
    return SKILL_ALIASES.get(s, s)


def to_years(v) -> float | None:
    """A years value as a number: the panel may store "4.2"; anything unreadable is None."""
    if v is None or isinstance(v, bool):
        return None
    try:
        return float(str(v).strip())
    except ValueError:
        return None


def skill_cap(skill: str | None, stated, total, ai_exp=None) -> float | None:
    """Years to answer for one skill, or None when there is nothing to answer from."""
    s = canon_skill(skill)
    stated, total, ai_exp = to_years(stated), to_years(total), to_years(ai_exp)
    if not s:
        return None
    if stated is None:
        if s not in AI_SKILLS or ai_exp is None:
            return None
        stated = ai_exp
    if ai_exp is not None and s in AI_SKILLS | AI_TOOLS:
        stated = min(stated, ai_exp)
    return stated if total is None else min(stated, total)
