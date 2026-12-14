"""Gate registry: name -> (input model, gate function). Add a gate by adding a module and one line here."""
from __future__ import annotations

from .account import AccountInput, account_gate
from .answer import AnswerInput, answer_gate
from .drivepath import PathInput, drivepath_gate
from .fit import FitInput, fit_gate
from .lint import LintInput, lint_gate
from .link import LinkInput, link_gate
from .memory import MemoryInput, memory_gate
from .outreach import OutreachSendInput, outreach_send_gate
from .referral import ReferralInput, ReferralSendInput, referral_gate, referral_send_gate
from .reply import ReplyInput, reply_gate
from .safety import SafetyInput, safety_gate
from .sync import SyncInput, sync_gate
from .tailor import TailorInput, tailor_gate
from .transition import TransitionInput, transition_gate

GATES = {
    "account": (AccountInput, account_gate),
    "fit": (FitInput, fit_gate),
    "answer": (AnswerInput, answer_gate),
    "safety": (SafetyInput, safety_gate),
    "transition": (TransitionInput, transition_gate),
    "tailor": (TailorInput, tailor_gate),
    "drivepath": (PathInput, drivepath_gate),
    "lint": (LintInput, lint_gate),
    "reply": (ReplyInput, reply_gate),
    "referral": (ReferralInput, referral_gate),
    "referral_send": (ReferralSendInput, referral_send_gate),
    "outreach_send": (OutreachSendInput, outreach_send_gate),
    "link": (LinkInput, link_gate),
    "memory": (MemoryInput, memory_gate),
    "sync": (SyncInput, sync_gate),
}

__all__ = [
    "GATES", "AccountInput", "AnswerInput", "FitInput", "LinkInput", "LintInput", "MemoryInput", "OutreachSendInput", "PathInput", "ReferralInput", "ReferralSendInput", "ReplyInput", "SafetyInput", "SyncInput", "TailorInput", "TransitionInput",
    "account_gate", "answer_gate", "drivepath_gate", "fit_gate", "link_gate", "lint_gate", "memory_gate", "outreach_send_gate", "referral_gate", "referral_send_gate", "reply_gate", "safety_gate", "sync_gate", "tailor_gate", "transition_gate",
]
