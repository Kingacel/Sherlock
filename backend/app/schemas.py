from typing import Literal

from pydantic import BaseModel, Field


class Meta(BaseModel):
    case_id: str | None = None
    doc_type: Literal["incoming_fir", "historical_solved_case"] = "incoming_fir"
    language: Literal["en", "ml", "mixed"] = "en"
    fir_number: str | None = None
    police_station: str | None = None
    applicable_sections: list[str] = []


class Classification(BaseModel):
    event_type: Literal["CRIME", "TRANSFER", "POLICE"] = "CRIME"
    event_subtype: str | None = None
    crime_category: str | None = None
    unusual_or_rare_elements: list[str] = []


class TimeWindow(BaseModel):
    incident_start: str | None = None
    incident_end: str | None = None
    reported_at: str | None = None


class CoreFacts(BaseModel):
    victim_or_target_type: str | None = None
    suspect_status_factual: str | None = None
    location_type_and_area: str | None = None
    time_window: TimeWindow = Field(default_factory=TimeWindow)
    entry_exit_method: str | None = None
    instruments_or_weapons: list[str] = []
    vehicles_used: list[str] = []
    modus_operandi_summary: str | None = None


class Quoted(BaseModel):
    source_quote: str
    quote_verified: bool | None = None  # None: no text layer to check against


class TimelineStep(Quoted):
    step: int
    time_ref: str | None = None
    event: str


class Evidence(Quoted):
    item: str
    category: Literal["physical", "forensic", "cctv", "digital", "witness", "tip", "circumstantial"]
    reliability: Literal["High", "Medium", "Low"]


class GapCheck(BaseModel):
    missing_critical_fields: list[str] = []
    unverified_or_conflicting_claims: list[str] = []


class Resolution(BaseModel):
    investigation_procedure: list[str] = []
    forensic_logical_reasoning: list[str] = []
    breakthrough_resolution: str | None = None


class Retrieval(BaseModel):
    bm25_keywords: list[str] = []
    sanitized_matching_text: str = Field(min_length=1)


class Extraction(BaseModel):
    doc_metadata: Meta = Field(default_factory=Meta)
    classification: Classification = Field(default_factory=Classification)
    core_facts: CoreFacts = Field(default_factory=CoreFacts)
    timeline: list[TimelineStep] = []
    evidence: list[Evidence] = []
    gap_check: GapCheck = Field(default_factory=GapCheck)
    historical_resolution: Resolution | None = None
    retrieval_fields: Retrieval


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
