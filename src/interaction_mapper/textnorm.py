"""Text normalisation, PII masking and natural-key helpers."""

from __future__ import annotations

import hashlib
import re

_FULLWIDTH_DIGITS = str.maketrans("０１２３４５６７８９", "0123456789")
_WHITESPACE = re.compile(r"\s+")

# 18-digit resident id: 6 area digits + a valid-looking birth date + 3 digits + check char.
ID_CARD_18 = re.compile(
    r"(?<![\dXx])"
    r"[1-9]\d{5}(?:18|19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx]"
    r"(?![\dXx])"
)
# Legacy 15-digit resident id.
ID_CARD_15 = re.compile(
    r"(?<!\d)\d{6}\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}(?!\d)"
)
BANK_CARD = re.compile(r"(?<!\d)\d{16,19}(?!\d)")
MOBILE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")

PII_KINDS = ("id_card", "bank_card", "mobile")
EMPTY_PII_COUNTS = {"id_card": 0, "bank_card": 0, "mobile": 0}


def normalize_text(value: str | None) -> str:
    """Full-width digits to ASCII, NBSP/BOM removed, whitespace runs collapsed."""

    if value is None:
        return ""
    text = str(value).translate(_FULLWIDTH_DIGITS)
    text = text.replace("\ufeff", "").replace("\u3000", " ")
    text = _WHITESPACE.sub(" ", text)
    return text.strip()


def normalize_key(value: str | None) -> str:
    """Comparison key used by synonym tables and name matching."""

    text = normalize_text(value).lower()
    text = text.replace("（", "(").replace("）", ")")
    return text.replace(" ", "")


def _keep_tail(value: str) -> str:
    return "*" * (len(value) - 4) + value[-4:]


def _mask_mobile(value: str) -> str:
    return value[:3] + "****" + value[-4:]


def mask_pii(text: str) -> tuple[str, dict[str, int]]:
    """Mask id cards / bank cards (keep last 4) and mobiles (middle 4 -> stars).

    Returns the masked text and a per-kind occurrence count. The counts are safe
    to report; the original values are never returned to the caller.
    """

    counts = dict(EMPTY_PII_COUNTS)

    def mask_id(match: re.Match[str]) -> str:
        counts["id_card"] += 1
        return _keep_tail(match.group(0))

    def mask_bank(match: re.Match[str]) -> str:
        counts["bank_card"] += 1
        return _keep_tail(match.group(0))

    def mask_mobile(match: re.Match[str]) -> str:
        counts["mobile"] += 1
        return _mask_mobile(match.group(0))

    masked = ID_CARD_18.sub(mask_id, text)
    masked = ID_CARD_15.sub(mask_id, masked)
    masked = BANK_CARD.sub(mask_bank, masked)
    masked = MOBILE.sub(mask_mobile, masked)
    return masked, counts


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
