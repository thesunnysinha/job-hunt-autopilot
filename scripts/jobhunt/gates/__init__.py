"""Gate registry: name -> (input model, gate function). Add a gate by adding a module and one line here."""
from __future__ import annotations

from .answer import AnswerInput, answer_gate
from .drivepath import PathInput, drivepath_gate
from .fit import FitInput, fit_gate
from .lint import LintInput, lint_gate
from .memory import MemoryInput, memory_gate
from .reply import ReplyInput, reply_gate
from .safety import SafetyInput, safety_gate
from .tailor import TailorInput, tailor_gate
from .transition import TransitionInput, transition_gate

GATES = {
    "fit": (FitInput, fit_gate),
    "answer": (AnswerInput, answer_gate),
    "safety": (SafetyInput, safety_gate),
    "transition": (TransitionInput, transition_gate),
    "tailor": (TailorInput, tailor_gate),
    "drivepath": (PathInput, drivepath_gate),
    "lint": (LintInput, lint_gate),
    "reply": (ReplyInput, reply_gate),
    "memory": (MemoryInput, memory_gate),
}

__all__ = [
    "GATES", "AnswerInput", "FitInput", "LintInput", "MemoryInput", "PathInput", "ReplyInput", "SafetyInput", "TailorInput", "TransitionInput",
    "answer_gate", "drivepath_gate", "fit_gate", "lint_gate", "memory_gate", "reply_gate", "safety_gate", "tailor_gate", "transition_gate",
]
