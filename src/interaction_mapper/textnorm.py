"""Text normalisation, separator-tolerant PII masking, residue guard, natural keys."""

from __future__ import annotations

import hashlib
import re
from datetime import date

_FULLWIDTH = str.maketrans("０１２３４５６７８９Ｘｘ", "0123456789Xx")
_WHITESPACE = re.compile(r"\s+")
_SEP = r"[ \-－—]?"

# Candidate spans. Separators (space, ASCII hyphen, full-width hyphen, em dash)
# may appear between any two digits, so "3301 0619 9203 145678" is one candidate.
CANDIDATE_18 = re.compile(r"(?<![\dXx])(?:\d[ \-－—]?){17}[\dXx](?![\dXx])")
CANDIDATE_15 = re.compile(r"(?<!\d)(?:\d[ \-－—]?){14}\d(?!\d)")
CANDIDATE_16_19 = re.compile(r"(?<!\d)(?:\d[ \-－—]?){15,18}\d(?!\d)")
CANDIDATE_11 = re.compile(r"(?<!\d)1[3-9](?:[ \-－—]?\d){9}(?!\d)")

# Kept for callers that only need the broad patterns (e.g. evidence needle extraction).
ID_CARD_18 = CANDIDATE_18
ID_CARD_15 = CANDIDATE_15
BANK_CARD = CANDIDATE_16_19
MOBILE = CANDIDATE_11

PII_KINDS = ("id_card", "bank_card", "mobile")
EMPTY_PII_COUNTS = {"id_card": 0, "bank_card": 0, "mobile": 0}


def normalize_text(value: str | None) -> str:
    """Full-width digits/X to ASCII, NBSP/BOM removed, whitespace runs collapsed."""

    if value is None:
        return ""
    text = str(value).translate(_FULLWIDTH)
    text = text.replace("\ufeff", "").replace("\u3000", " ")
    text = _WHITESPACE.sub(" ", text)
    return text.strip()


def normalize_key(value: str | None) -> str:
    """Comparison key used by synonym tables and name matching."""

    text = normalize_text(value).lower()
    text = text.replace("（", "(").replace("）", ")")
    return text.replace(" ", "")


def _compact(value: str) -> str:
    return "".join(char for char in value if char.isdigit() or char in "Xx")


def _valid_id18(value: str) -> bool:
    digits = _compact(value)
    if len(digits) != 18 or not digits[:17].isdigit():
        return False
    year, month, day = int(digits[6:10]), int(digits[10:12]), int(digits[12:14])
    if not 1900 <= year <= 2029:
        return False
    try:
        date(year, month, day)
    except ValueError:
        return False
    return True


def _valid_id15(value: str) -> bool:
    digits = _compact(value)
    if len(digits) != 15 or not digits.isdigit():
        return False
    try:
        date(1900 + int(digits[6:8]), int(digits[8:10]), int(digits[10:12]))
    except ValueError:
        return False
    return True


def _checksum_ok(digits: str) -> bool:
    if len(digits) != 18 or not digits[:17].isdigit():
        return False
    weights = (7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2)
    total = sum(int(char) * weight for char, weight in zip(digits[:17], weights))
    return "10X98765432"[total % 11] == digits[17].upper()


def _mask_span(value: str, keep_head: int, keep_tail: int) -> tuple[str, int]:
    digits = [index for index, char in enumerate(value) if char.isdigit()]
    keep = set(digits[-keep_tail:]) if keep_tail else set()
    if keep_head:
        keep |= set(digits[:keep_head])
    chars = list(value)
    for index, char in enumerate(value):
        if char.isdigit() and index not in keep:
            chars[index] = "*"
        elif char in "Xx":
            chars[index] = "*"
    return "".join(chars), len(digits)


def mask_pii(text: str) -> tuple[str, dict[str, int]]:
    """Mask ID/bank cards (keep last 4) and mobiles (middle 4), separator tolerant.

    The text is normalised first (full-width digits -> ASCII), candidates may carry
    spaces/hyphens between digits, and the original values are never returned.
    """

    text = normalize_text(text)
    counts = dict(EMPTY_PII_COUNTS)
    occupied = [False] * len(text)
    edits: list[tuple[int, int, str]] = []

    def collect(pattern: re.Pattern[str], kind: str, keep_head: int, keep_tail: int,
                validator=None) -> None:
        for match in pattern.finditer(text):
            start, end = match.span()
            if any(occupied[start:end]):
                continue
            value = text[start:end]
            if validator is not None and not validator(value):
                continue
            masked, digit_count = _mask_span(value, keep_head, keep_tail)
            if digit_count == 0:
                continue
            for index in range(start, end):
                occupied[index] = True
            edits.append((start, end, masked))
            counts[kind] += 1

    collect(CANDIDATE_18, "id_card", 0, 4, _valid_id18)
    collect(CANDIDATE_15, "id_card", 0, 4, _valid_id15)
    collect(CANDIDATE_16_19, "bank_card", 0, 4)
    collect(CANDIDATE_11, "mobile", 3, 4)

    if not edits:
        return text, counts
    edits.sort()
    parts: list[str] = []
    cursor = 0
    for start, end, masked in edits:
        parts.append(text[cursor:start])
        parts.append(masked)
        cursor = end
    parts.append(text[cursor:])
    return "".join(parts), counts


def find_pii_residue(text: str) -> list[str]:
    """Return residue reasons for masked text: long digit runs, valid ID, mobile.

    Called before persistence; a non-empty list means the row must not be stored.
    The returned reasons never contain the original value.
    """

    text = normalize_text(text)
    reasons: list[str] = []
    if re.search(r"(?<!\d)(?:\d[ \-－—]?){10,}\d(?!\d)", text):
        reasons.append("long_digit_run")
    for match in CANDIDATE_18.finditer(text):
        if _checksum_ok(_compact(match.group(0))):
            reasons.append("id_checksum")
            break
    if CANDIDATE_11.search(text):
        reasons.append("mobile")
    return reasons


def pii_message(counts: dict[str, int], where: str = "正文") -> str:
    labels = {"id_card": "身份证号", "bank_card": "银行卡号", "mobile": "手机号"}
    parts = [f"{labels[kind]} {counts[kind]} 处" for kind in PII_KINDS if counts.get(kind)]
    return (
        f"{where}含" + "、".join(parts)
        + "，已脱敏（证件号/银行卡号仅保留后 4 位，手机号中间 4 位打星）"
    )


def natural_key(company_match_key: str, occurred_on: str, interaction_type: str, content: str) -> str:
    """SHA-256 over company match key + date + type + first 50 chars of content."""

    normalized = _WHITESPACE.sub(" ", content or "").strip()
    payload = "|".join([company_match_key, occurred_on, interaction_type, normalized[:50]])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def truncate_content(text: str, limit: int = 5000) -> tuple[str, bool, int]:
    if len(text) <= limit:
        return text, False, len(text)
    return text[:limit], True, len(text)
