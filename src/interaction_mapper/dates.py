"""Date parsing and multi-entry splitting for one free-text cell."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

# The platform stores occurrences in UTC+8; a fixed offset keeps behaviour
# identical on machines without an IANA tz database (e.g. plain Windows).
TZ = timezone(timedelta(hours=8), name="Asia/Shanghai")

DATE_RE = re.compile(
    r"(?P<year>\d{4})\s*[-/.年]\s*(?P<month>\d{1,2})\s*[-/.月]\s*(?P<day>\d{1,2})\s*日?"
)
TIME_RE = re.compile(r"\s*(?P<hour>[01]?\d|2[0-3])\s*[:：]\s*(?P<minute>[0-5]\d)")

SEPARATOR_CHARS = set("；;。\n\r")
_LEADING_TRIM = " ，,；;。、:：\t"


class InvalidDateError(ValueError):
    """A date-shaped token exists but its year/month/day is impossible."""


@dataclass(frozen=True)
class ParsedWhen:
    occurred_at: datetime
    precision: str  # day | minute
    end: int


@dataclass(frozen=True)
class Segment:
    text: str
    parsed: ParsedWhen | None


def match_datetime_prefix(value: str, start: int = 0) -> ParsedWhen | None:
    """Parse a date (optionally followed by HH:MM) starting at the given offset."""

    match = DATE_RE.match(value, start)
    if not match:
        return None
    try:
        occurred = date(int(match["year"]), int(match["month"]), int(match["day"]))
    except ValueError as exc:
        raise InvalidDateError(f"无法解析的日期 {match.group(0)!r}: {exc}") from exc

    end = match.end()
    time_match = TIME_RE.match(value, end)
    if time_match:
        hour = int(time_match["hour"])
        minute = int(time_match["minute"])
        return ParsedWhen(
            datetime(occurred.year, occurred.month, occurred.day, hour, minute, tzinfo=TZ),
            "minute",
            time_match.end(),
        )
    return ParsedWhen(
        datetime(occurred.year, occurred.month, occurred.day, tzinfo=TZ), "day", end
    )


def _is_entry_boundary(text: str, position: int) -> bool:
    """A split point is the cell start or a date right after a written separator.

    Dates that merely appear inside a sentence ("预计 2026-12-01 签约") do not
    split the entry.
    """

    if position == 0:
        return True
    index = position - 1
    while index >= 0 and text[index] in " \t":
        index -= 1
    return index >= 0 and text[index] in SEPARATOR_CHARS


def split_segments(text: str) -> list[Segment]:
    text = text or ""
    starts: list[int] = []
    for match in DATE_RE.finditer(text):
        if _is_entry_boundary(text, match.start()):
            starts.append(match.start())

    if not starts:
        return [Segment(text.strip(), None)]

    cuts = sorted({0, *[start for start in starts if start > 0]})
    segments: list[Segment] = []
    for index, cut in enumerate(cuts):
        end = cuts[index + 1] if index + 1 < len(cuts) else len(text)
        chunk = text[cut:end].strip().strip("；;。").strip()
        if not chunk:
            continue
        parsed = match_datetime_prefix(chunk)
        if parsed is not None:
            remainder = chunk[parsed.end:].lstrip(_LEADING_TRIM).strip()
            segments.append(Segment(remainder, parsed))
        else:
            segments.append(Segment(chunk, None))
    return segments or [Segment("", None)]
