"""Domain models for the interaction record mapper (source_type=interaction_record)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

ERROR = "error"
WARNING = "warning"

# Issue codes required by the order plus row-level structural codes.
COMPANY_UNMATCHED = "COMPANY_UNMATCHED"
CONTACT_UNMATCHED = "CONTACT_UNMATCHED"
STAFF_UNMATCHED = "STAFF_UNMATCHED"
MULTI_ENTRY_SPLIT = "MULTI_ENTRY_SPLIT"
TEXT_TRUNCATED = "TEXT_TRUNCATED"
PII_IN_NOTES = "PII_IN_NOTES"
TAG_UNKNOWN = "TAG_UNKNOWN"
DUPLICATE_SKIPPED = "DUPLICATE_SKIPPED"
NEXT_FOLLOW_UP_INVALID = "NEXT_FOLLOW_UP_INVALID"
EMPTY_CONTENT = "EMPTY_CONTENT"
INVALID_DATE = "INVALID_DATE"
INTERACTION_TYPE_UNKNOWN = "INTERACTION_TYPE_UNKNOWN"
PII_GUARD_TRIGGERED = "PII_GUARD_TRIGGERED"

CONTENT_MAX_CHARS = 5000
INTERACTION_TYPES = ("visit", "call", "im", "meeting", "email", "event_chat")
DATE_PRECISIONS = ("day", "minute")

SEVERITY_BY_CODE = {
    COMPANY_UNMATCHED: ERROR,
    INVALID_DATE: ERROR,
    INTERACTION_TYPE_UNKNOWN: ERROR,
    PII_GUARD_TRIGGERED: ERROR,
    CONTACT_UNMATCHED: WARNING,
    STAFF_UNMATCHED: WARNING,
    MULTI_ENTRY_SPLIT: WARNING,
    TEXT_TRUNCATED: WARNING,
    PII_IN_NOTES: WARNING,
    TAG_UNKNOWN: WARNING,
    DUPLICATE_SKIPPED: WARNING,
    NEXT_FOLLOW_UP_INVALID: WARNING,
    EMPTY_CONTENT: WARNING,
}


@dataclass(frozen=True)
class Company:
    company_id: str
    match_key: str
    name: str
    aliases: tuple[str, ...] = ()


@dataclass(frozen=True)
class Contact:
    contact_id: str
    company_id: str
    match_key: str
    name: str


@dataclass(frozen=True)
class Staff:
    staff_user_id: str
    employee_no: str
    name: str


@dataclass(frozen=True)
class Issue:
    """One import issue. Messages never contain an unmasked PII value."""

    code: str
    message: str
    source_row_no: int
    source_segment_no: int = -1
    natural_key: str | None = None
    severity: str = ""

    def __post_init__(self) -> None:
        if not self.severity:
            object.__setattr__(self, "severity", SEVERITY_BY_CODE.get(self.code, WARNING))


@dataclass
class InteractionDraft:
    """One mapped interaction before persistence."""

    source_row_no: int
    source_segment_no: int
    company_id: str
    company_match_key: str
    contact_id: str | None
    contact_match_key: str | None
    staff_user_id: str | None
    staff_employee_no: str | None
    interaction_type: str
    occurred_at: datetime
    date_precision: str
    content: str
    tags: list[str]
    next_step: str | None
    next_follow_up_on: date | None
    source_attachment_name: str | None
    natural_key: str
    stored: str = "pending"


@dataclass
class RowResult:
    source_row_no: int
    status: str = "mapped"  # mapped | imported | duplicate | failed
    company_match_key: str | None = None
    interactions: list[InteractionDraft] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)

    @property
    def error_codes(self) -> list[str]:
        return sorted({issue.code for issue in self.issues if issue.severity == ERROR})

    @property
    def warning_codes(self) -> list[str]:
        return sorted({issue.code for issue in self.issues if issue.severity == WARNING})
