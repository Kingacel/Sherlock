"""Contracts shared by all four folders. Change only with all members' review.

Missing, null or wrongly typed values fall back to defaults instead of raising.
"""
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator


class Tolerant(BaseModel):
    model_config = ConfigDict(coerce_numbers_to_str=True)

    @field_validator("*", mode="wrap")
    @classmethod
    def fall_back(cls, value, handler, info):
        default = cls.model_fields[info.field_name].get_default(call_default_factory=True)
        if value is None:
            return default
        if isinstance(default, list) and isinstance(value, str):
            value = [value] if value.strip() else []
        tries = [value, value.lower(), value.upper(), value.capitalize()] if isinstance(value, str) else [value]
        for attempt in tries:
            try:
                return handler(attempt)
            except ValidationError:
                pass
        if not isinstance(value, list):
            return default
        kept = []  # keep the good items, drop the bad ones
        for item in value:
            try:
                kept += handler([item])
            except ValidationError:
                pass
        return kept


class Meta(Tolerant):
    case_id: str | None = None
    doc_type: Literal["incoming_fir", "historical_solved_case"] = "incoming_fir"
    language: Literal["en", "ml", "mixed"] = "en"
    fir_number: str | None = None
    police_station: str | None = None
    applicable_sections: list[str] = []


class Classification(Tolerant):
    event_type: Literal["CRIME", "TRANSFER", "POLICE"] = "CRIME"
    event_subtype: str | None = None
    crime_category: str | None = None
    unusual_or_rare_elements: list[str] = []


class TimeWindow(Tolerant):
    incident_start: str | None = None
    incident_end: str | None = None
    reported_at: str | None = None


class CoreFacts(Tolerant):
    victim_or_target_type: str | None = None
    suspect_status_factual: str | None = None
    location_type_and_area: str | None = None
    time_window: TimeWindow = Field(default_factory=TimeWindow)
    entry_exit_method: str | None = None
    instruments_or_weapons: list[str] = []
    vehicles_used: list[str] = []
    modus_operandi_summary: str | None = None


class Quoted(Tolerant):
    source_quote: str = ""
    quote_verified: bool | None = None  # None: no text layer to check against


class TimelineStep(Quoted):
    step: int = 0
    time_ref: str | None = None
    event: str = ""


class Evidence(Quoted):
    item: str = ""
    category: Literal["physical", "forensic", "cctv", "digital", "witness", "tip", "circumstantial"] = "circumstantial"
    reliability: Literal["High", "Medium", "Low"] = "Low"


class GapCheck(Tolerant):
    missing_critical_fields: list[str] = []
    unverified_or_conflicting_claims: list[str] = []


class Resolution(Tolerant):
    investigation_procedure: list[str] = []
    forensic_logical_reasoning: list[str] = []
    breakthrough_resolution: str | None = None


class Retrieval(Tolerant):
    bm25_keywords: list[str] = []
    sanitized_matching_text: str = ""


class Extraction(Tolerant):
    doc_metadata: Meta = Field(default_factory=Meta)
    classification: Classification = Field(default_factory=Classification)
    core_facts: CoreFacts = Field(default_factory=CoreFacts)
    timeline: list[TimelineStep] = []
    evidence: list[Evidence] = []
    gap_check: GapCheck = Field(default_factory=GapCheck)
    historical_resolution: Resolution | None = None
    retrieval_fields: Retrieval = Field(default_factory=Retrieval)


class Login(BaseModel):
    badge_number: str
    password: str


class Answer(BaseModel):
    qa_id: int
    answer_text: str = Field(min_length=1, max_length=2000)


class Reply(BaseModel):
    answers: list[Answer]


class Analyze(BaseModel):
    top_k: int = Field(5, ge=1, le=10)


@dataclass(frozen=True)
class Case:
    case_id: str
    text: str


@dataclass(frozen=True)
class Triple:
    """Is `query` more similar to `b` or to `c`?"""

    query: Case
    b: Case
    c: Case
    label: str  # "B" or "C"


@dataclass(frozen=True)
class Match:
    case_id: str
    score: float  # higher means more similar
