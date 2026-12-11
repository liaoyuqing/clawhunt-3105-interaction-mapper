"""Report serialisation and line-by-line comparison helpers."""

from __future__ import annotations

from typing import Any

from .models import RowResult

INTERACTION_FIELDS = (
    "segment",
    "interaction_type",
    "occurred_at",
    "date_precision",
    "company_match_key",
    "contact_match_key",
    "staff_employee_no",
    "tags",
    "next_step",
    "next_follow_up_on",
    "source_attachment_name",
    "content",
)
ROW_FIELDS = ("row_no", "status", "company_match_key", "warnings", "errors", "interactions")
COMPARE_FIELDS = ("status", "company_match_key", "warnings", "errors", "interactions")


def _occurred_at(draft) -> str:
    if draft.date_precision == "day":
        return draft.occurred_at.date().isoformat()
    return draft.occurred_at.isoformat()


def draft_to_dict(draft) -> dict[str, Any]:
    return {
        "segment": draft.source_segment_no,
        "interaction_type": draft.interaction_type,
        "occurred_at": _occurred_at(draft),
        "date_precision": draft.date_precision,
        "company_match_key": draft.company_match_key,
        "contact_match_key": draft.contact_match_key,
        "staff_employee_no": draft.staff_employee_no,
        "tags": list(draft.tags),
        "next_step": draft.next_step,
        "next_follow_up_on": (
            draft.next_follow_up_on.isoformat() if draft.next_follow_up_on else None
        ),
        "source_attachment_name": draft.source_attachment_name,
        "content": draft.content,
        "natural_key": draft.natural_key,
        "stored": draft.stored,
    }


def row_to_dict(result: RowResult) -> dict[str, Any]:
    return {
        "row_no": result.source_row_no,
        "status": result.status,
        "company_match_key": result.company_match_key,
        "warnings": result.warning_codes,
        "errors": result.error_codes,
        "issues": [
            {
                "code": issue.code,
                "severity": issue.severity,
                "message": issue.message,
                "segment": issue.source_segment_no,
                "natural_key": issue.natural_key,
            }
            for issue in result.issues
        ],
        "interactions": [draft_to_dict(draft) for draft in result.interactions],
    }


def build_report(results: list[RowResult], source: str) -> dict[str, Any]:
    rows = [row_to_dict(result) for result in results]
    warnings: dict[str, int] = {}
    errors: dict[str, int] = {}
    for row in rows:
        for code in row["warnings"]:
            warnings[code] = warnings.get(code, 0) + 1
        for code in row["errors"]:
            errors[code] = errors.get(code, 0) + 1
    status_counts: dict[str, int] = {}
    for row in rows:
        status_counts[row["status"]] = status_counts.get(row["status"], 0) + 1
    interactions = sum(len(row["interactions"]) for row in rows)
    inserted = sum(
        1 for row in rows for draft in row["interactions"] if draft["stored"] in ("pending", "inserted")
    )
    return {
        "source": source,
        "summary": {
            "rows": len(rows),
            "status": status_counts,
            "interactions": interactions,
            "interactions_to_insert": inserted,
            "interactions_duplicate": interactions - inserted,
            "warnings": warnings,
            "errors": errors,
        },
        "rows": rows,
    }


def project_row(row: dict[str, Any]) -> dict[str, Any]:
    """Business projection compared against the expected answer file."""

    return {
        "row_no": row["row_no"],
        "status": row["status"],
        "company_match_key": row["company_match_key"],
        "warnings": row["warnings"],
        "errors": row["errors"],
        "interactions": [
            {field: draft[field] for field in INTERACTION_FIELDS}
            for draft in row["interactions"]
        ],
    }


def compare_rows(report: dict[str, Any], expected: dict[str, Any]) -> list[str]:
    actual_rows = [project_row(row) for row in report["rows"]]
    expected_rows = [project_row(row) for row in expected["rows"]]
    diffs: list[str] = []
    if len(actual_rows) != len(expected_rows):
        diffs.append(f"row count actual={len(actual_rows)} expected={len(expected_rows)}")
    for actual, wanted in zip(actual_rows, expected_rows):
        row_no = wanted["row_no"]
        for field in ("status", "company_match_key", "warnings", "errors"):
            if actual[field] != wanted[field]:
                diffs.append(
                    f"row {row_no} field {field}: actual={actual[field]!r} expected={wanted[field]!r}")
        if len(actual["interactions"]) != len(wanted["interactions"]):
            diffs.append(
                f"row {row_no} interaction count actual={len(actual['interactions'])} "
                f"expected={len(wanted['interactions'])}")
        for index, (got, want) in enumerate(
                zip(actual["interactions"], wanted["interactions"]), start=1):
            for field in INTERACTION_FIELDS:
                if got[field] != want[field]:
                    diffs.append(
                        f"row {row_no} segment {index} field {field}: "
                        f"actual={got[field]!r} expected={want[field]!r}")
    return diffs
