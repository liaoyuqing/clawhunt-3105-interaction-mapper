"""PII masking, truncation and natural-key tests."""

from __future__ import annotations

from interaction_mapper.textnorm import (
    mask_pii,
    natural_key,
    normalize_key,
    pii_message,
    truncate_content,
)


def test_id_card_and_mobile_are_masked():
    raw = "身份证 330106199203145678，手机 13812345678"
    masked, counts = mask_pii(raw)
    assert masked == "身份证 **************5678，手机 138****5678"
    assert counts == {"id_card": 1, "bank_card": 0, "mobile": 1}
    assert "330106199203145678" not in masked
    assert "13812345678" not in masked


def test_bank_card_keeps_last_four():
    masked, counts = mask_pii("账号 6222020200112233445")
    assert masked == "账号 ***************3445"
    assert counts["bank_card"] == 1


def test_legacy_15_digit_id_is_masked():
    masked, counts = mask_pii("旧证件 330106920314567")
    assert masked == "旧证件 ***********4567"
    assert counts["id_card"] == 1


def test_pii_message_reports_only_counts():
    _, counts = mask_pii("330106199203145678 / 13812345678")
    message = pii_message(counts)
    assert "身份证号 1 处" in message and "手机号 1 处" in message
    assert "330106199203145678" not in message
    assert "13812345678" not in message


def test_truncate_at_5000_characters():
    text = "明" * 5200
    truncated, was_truncated, original = truncate_content(text)
    assert was_truncated is True
    assert original == 5200
    assert len(truncated) == 5000


def test_natural_key_is_sha256_of_normalised_prefix():
    key = natural_key("杭州云杉智能科技", "2026-04-10", "call", "a" * 80)
    assert len(key) == 64
    assert key == natural_key("杭州云杉智能科技", "2026-04-10", "call", "a" * 50 + "tail")
    assert key != natural_key("杭州云杉智能科技", "2026-04-11", "call", "a" * 80)
    assert normalize_key("  杭州 云杉（智能） ") == "杭州云杉(智能)"
