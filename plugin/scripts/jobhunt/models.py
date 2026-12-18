"""Profile and Job: the facts every gate reasons about."""
from __future__ import annotations

from typing import Literal

from pydantic import Field

from .common import Strict


class Profile(Strict):
    total_exp: float = Field(ge=0, le=60)
    skill_years: dict[str, float] = Field(default_factory=dict)
    ai_exp: float | None = Field(default=None, ge=0, le=60, description="panel aiExp: years of AI, ML and LLM work; caps and fills those skills")
    ctc_current: float | None = Field(default=None, ge=0)
    ctc_expected: float | None = Field(default=None, ge=0)
    ctc_min: float | None = Field(default=None, ge=0)
    notice_days: int | None = Field(default=None, ge=0, le=365)
    notice_rule: Literal["longer", "shorter", "nearest", "ask"] | None = Field(
        default=None,
        description="profile noticeOptionRule: which option to pick when a form does not offer the exact notice period; unset keeps the next longer option and flags it",
    )
    locations: list[str] = Field(default_factory=list)
    deal_breakers: list[str] = Field(default_factory=list)
    mnc_relax: bool = False
    max_exp_gap: float = Field(default=2.0, ge=0)
    facts: dict[str, str] = Field(default_factory=dict, description="stated facts and preferences, e.g. linkedin, website, office_5_days")
    avoid_ats: list[str] = Field(default_factory=list, description="applicant tracking systems to skip, e.g. PyjamaHR")
    year_rounding: Literal["exact", "nearest", "up", "down"] = Field(default="exact", description="how to answer a whole-number years field when the real value has decimals: exact means ask the user once")
    quick_apply_only: bool = Field(default=False, description="apply only through the platform's own quick, easy or one-click apply; never on a company site or another site")


class Job(Strict):
    company: str = Field(min_length=1)
    role: str = Field(min_length=1)
    platform: str = Field(min_length=1)
    location: str = ""
    remote: bool = False
    min_exp: float | None = Field(default=None, ge=0)
    salary_max_lpa: float | None = Field(default=None, ge=0)
    is_mnc: bool = False
    text: str = ""
    ats: str | None = Field(default=None, description="applicant tracking system behind the apply flow, if known")
    apply_url: str = Field(default="", description="where the apply button leads, when it leaves the platform")
    listing_id: str | None = Field(default=None, description="ats:board:postingId or platform:id from jobhunt_match.py identity; null when the link has none")
    apply_mode: Literal["quick", "easy", "one_click", "external", "manual"] | None = Field(
        default=None,
        description="how the job is applied to: quick, easy and one_click stay on the platform; external leaves it (company site, ATS, recruiter page); manual needs the user; null when the page does not say",
    )
