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

Copied as written: the body of find_bad_word (renamed find_word), label_has, and the TOTAL_EXPERIENCE_TERMS
list. Our own, built from the original's idea that total experience answers only a question about the total:
is_total_experience_question (the original tested for a total phrase and none of the words "in", "with",
"using" or "on"; this one first drops wording about units or how to answer, such as "(in years)" or "in
total", and then counts a question as total only when every word is a total-experience or framing word, so
"Total Experience (in years)" and "Years of experience in IT" are total questions and "years of relevant
experience" is not), strip_noise and skill_from_years_question. See THIRD_PARTY_NOTICES.md.
"""
from __future__ import annotations

import re

# The user's total experience only answers a question that asks for the total.
TOTAL_EXPERIENCE_TERMS = ["years of experience", "years experience", "work experience", "working experience",
                          "professional experience", "total experience", "overall experience", "industry experience",
                          "years of work", "technical experience", "years of technical", "engineering experience"]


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


# Wording that says how to answer, not what about: "(in years)", "in total", "based on your resume",
# "please answer in whole numbers". Taken out before looking for a skill.
_NOISE = re.compile(r"\((?:in\s+)?(?:years?|yrs?|months?)\.?\)|\b(?:in|on)\s+(?:whole\s+)?(?:years?|yrs?|months?|numbers?|figures?|total)\b\.?|"
                    r"\bbased\s+on\s+(?:your\s+|the\s+)?(?:resume|cv|profile|experience)\b|\b(?:in|as)\s+(?:a\s+)?decimals?\b|"
                    r"\b(?:please\s+)?(?:answer|enter|reply|respond)\s+(?:in|with|as)\s+(?:a\s+)?(?:whole\s+numbers?|numbers?|digits?|numeric|decimals?)\b\s*[:.]?",
                    re.I)
# Words that leave a years question about the whole career. Every word of TOTAL_EXPERIENCE_TERMS is one, so
# a question built only from them asks for the total. A named skill ("Kubernetes", "with Python") narrows it,
# and then the total is not an answer; role or "relevant" wording names no skill and keeps the old rule.
_GENERIC = {w for t in TOTAL_EXPERIENCE_TERMS for w in t.split()} | {
    "how", "many", "much", "number", "no", "of", "year", "yrs", "yr", "exp", "experience", "do", "does", "you", "your",
    "have", "has", "what", "is", "are", "the", "a", "an", "total", "overall", "full", "time", "full-time", "it", "software",
    "industry", "career", "till", "date", "so", "far", "now", "current", "currently", "approx", "approximately",
    # "in IT", "in the software industry", "please enter your total years": these only frame the question. A
    # word like "in" or "with" narrows it only together with a skill word, and that word is not generic.
    "in", "on", "with", "please", "enter", "mention", "provide", "specify", "state", "possess", "possessed", "gained"}


def strip_noise(label: str) -> str:
    """The label without wording about units or how to answer, for finding what a question is about."""
    return _NOISE.sub(" ", label)


def _words(text: str) -> list[str]:
    """Lower-case words, with a trailing dot dropped so "Exp." and "No." read as "exp" and "no"."""
    return [w.rstrip(".") for w in re.findall(r"[a-z0-9+#][a-z0-9+#./-]*", text.lower())]


def is_total_experience_question(label: str) -> bool:
    """True only when a years question asks for the whole career: once wording about units is taken out,
    every word is a total-experience word. "Total Exp (Years)", "Years of IT experience" and "How many years
    of experience do you have in total?" ask for the total; "How many years of Kubernetes experience",
    "years of experience with Python" and "years of relevant experience" do not, and the user's total is a
    false answer to them."""
    words = _words(strip_noise(label))
    anchored = any(w in ("experience", "exp") for w in words) or label_has(label.lower(), *TOTAL_EXPERIENCE_TERMS)
    return bool(words) and anchored and all(w in _GENERIC for w in words)


_SKILL_BEFORE = re.compile(r"\byears?\s+of\s+([A-Za-z0-9+#./-]+(?:\s+[A-Za-z0-9+#./-]+){0,4}?)\s+(?:experience|exp)\b", re.I)
_LEAD = {"hands-on", "hands", "on", "practical", "professional", "commercial", "working", "relevant", "real-world", "production"}


def skill_from_years_question(label: str) -> str | None:
    """The skill a "years of <skill> experience" question names, such as "Kubernetes" in "How many years of
    Kubernetes experience do you have?", else None. Our own addition beside the original's rule, which only
    declines to answer such a question with the total."""
    m = _SKILL_BEFORE.search(strip_noise(label))
    if not m:
        return None
    # "years of total Python experience" names Python: framing words around the skill are dropped.
    words = [w for w in m.group(1).split() if w.lower() not in _LEAD and w.lower().rstrip(".") not in _GENERIC]
    if not words:
        return None
    return " ".join(words)


_SKILL_AFTER = re.compile(r"\b(?:with|using|in|on)\s+(?:the\s+)?([A-Za-z0-9+#][A-Za-z0-9+#./-]*)", re.I)


def named_skill(label: str) -> str | None:
    """A skill the years question names, before "experience" or after "in", "with", "using" or "on", or None.
    "Years of relevant experience" names none: it is left to the old rule, which answers with the total."""
    if is_total_experience_question(label):
        return None
    before = skill_from_years_question(label)
    if before:
        return before
    m = _SKILL_AFTER.search(strip_noise(label))
    return m.group(1) if m and m.group(1).lower().rstrip(".") not in _GENERIC else None
