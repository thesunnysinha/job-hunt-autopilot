"""Profile and Job: the facts every gate reasons about."""
from __future__ import annotations

from pydantic import Field

from .common import Strict


class Profile(Strict):
    total_exp: float = Field(ge=0, le=60)
    skill_years: dict[str, float] = Field(default_factory=dict)
    ctc_current: float | None = Field(default=None, ge=0)
    ctc_expected: float | None = Field(default=None, ge=0)
    ctc_min: float | None = Field(default=None, ge=0)
    notice_days: int | None = Field(default=None, ge=0, le=365)
    locations: list[str] = Field(default_factory=list)
    deal_breakers: list[str] = Field(default_factory=list)
    mnc_relax: bool = False
    max_exp_gap: float = Field(default=2.0, ge=0)
    facts: dict[str, str] = Field(default_factory=dict, description="stated facts and preferences, e.g. linkedin, website, office_5_days")
    avoid_ats: list[str] = Field(default_factory=list, description="applicant tracking systems to skip, e.g. PyjamaHR")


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
