"""Contracts between the four folders. Change only with all members' review."""
from dataclasses import dataclass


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
