"""Tag splitting and synonym mapping."""

from __future__ import annotations

import re

from .textnorm import normalize_key

_TAG_SEPARATORS = re.compile(r"[、/／，,；;\n]+")


def split_tag_tokens(value: str) -> list[str]:
    tokens = [token.strip() for token in _TAG_SEPARATORS.split(value or "")]
    return [token for token in tokens if token]


def map_tags(tokens: list[str], synonyms: dict[str, str]) -> tuple[list[str], list[str]]:
    """Return (mapped tags in source order, unknown tags)."""

    mapped: list[str] = []
    unknown: list[str] = []
    for token in tokens:
        canonical = synonyms.get(normalize_key(token))
        if canonical is None:
            if token not in unknown:
                unknown.append(token)
            if token not in mapped:
                mapped.append(token)
        elif canonical not in mapped:
            mapped.append(canonical)
    return mapped, unknown
