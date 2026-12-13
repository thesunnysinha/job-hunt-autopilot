"""Whole-word question wording rules shared by the answer matcher and the answer gate.

Ported from Auto_job_applier_linkedIn by GodsScion (runAiBot.py: find_bad_word, label_has,
total_experience_terms, skill_qualifier_terms), https://github.com/GodsScion/Auto_job_applier_linkedIn,
under the MIT License:

    MIT License

    Copyright (c) 2024-2026 Sai Vignesh Golla

    Permission is hereby granted, free of charge, to any person obtaining a copy
    of this software and associated documentation files (the "Software"), to deal
    in the Software without restriction, including without limitation the rights
    to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
    copies of the Software, and to permit persons to whom the Software is
    furnished to do so, subject to the following conditions:

    The above copyright notice and this permission notice shall be included in all
    copies or substantial portions of the Software.

    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
    IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
    FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
    AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
    LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
    OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
    SOFTWARE.

Changes from the original: renamed find_bad_word to find_word, and added is_total_experience_question and
skill_from_years_question, which apply the original's rule (a total answers only a question that asks for
the total) as functions. See THIRD_PARTY_NOTICES.md.
"""
from __future__ import annotations

import re

# The user's total experience only answers a question that asks for the total.
TOTAL_EXPERIENCE_TERMS = ["years of experience", "years experience", "work experience", "working experience",
                          "professional experience", "total experience", "overall experience", "industry experience",
                          "years of work", "technical experience", "years of technical", "engineering experience"]
# ...and not when the question is narrowed to one skill: "years of experience IN Kubernetes",
# "experience WITH Python", "how many years USING AWS".
SKILL_QUALIFIER_TERMS = ["in", "with", "using", "on"]
# "(in years)" names a unit, not a skill, so it is taken out before the qualifier test.
_IN_UNITS = re.compile(r"\b(?:in|on)\s+(?:years?|yrs?|months?|numbers?|figures?)\b", re.I)


def find_word(text: str, words: list[str]) -> str | None:
    """The first entry of words that appears in text as a whole word, else None. Boundaries apply only on
    the alphanumeric edges of a phrase, so ".NET" still matches "ASP.NET" while "java" does not match
    "JavaScript"."""
    for word in words:
        word = str(word).strip()
        if not word:
            continue
        left = r"(?<!\w)" if word[0].isalnum() or word[0] == "_" else ""
        right = r"(?!\w)" if word[-1].isalnum() or word[-1] == "_" else ""
        if re.search(left + re.escape(word) + right, text, re.IGNORECASE):
            return word
    return None


def label_has(label: str, *words: str) -> bool:
    """Whole-word test for a question label: "state" does not match "United States"."""
    return find_word(label, list(words)) is not None


def is_total_experience_question(label: str) -> bool:
    """True only when the question asks for total experience: it uses a total-experience phrase and is not
    narrowed to one skill. "How many years of Kubernetes experience" and "years of experience with Python"
    are skill questions, and the user's total is a false answer to them."""
    unit_free = _IN_UNITS.sub(" ", label)  # "Total experience (in years)" names a unit, not a skill
    return find_word(unit_free, TOTAL_EXPERIENCE_TERMS) is not None and find_word(unit_free, SKILL_QUALIFIER_TERMS) is None



_SKILL_BEFORE = re.compile(r"\byears?\s+of\s+(?:hands[- ]on\s+|practical\s+|professional\s+|commercial\s+|working\s+|relevant\s+)?"
                           r"([A-Za-z0-9+#./-]+(?:\s+[A-Za-z0-9+#./-]+){0,3}?)\s+(?:experience|exp)\b", re.I)
_NOT_A_SKILL = {"work", "working", "professional", "total", "overall", "industry", "technical", "engineering",
                "relevant", "hands-on", "practical", "commercial", "full-time", "full time", "it", "software"}


def skill_from_years_question(label: str) -> str | None:
    """The skill a "years of <skill> experience" question names, such as "Kubernetes" in "How many years of
    Kubernetes experience do you have?", else None. Our own addition beside the original's rule: the original
    only declines to answer such a question with the total."""
    m = _SKILL_BEFORE.search(label)
    if not m:
        return None
    skill = m.group(1).strip()
    return None if skill.lower() in _NOT_A_SKILL else skill
