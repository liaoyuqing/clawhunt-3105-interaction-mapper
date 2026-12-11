"""Date splitting and precision tests."""

from __future__ import annotations

import pytest

from interaction_mapper.dates import InvalidDateError, match_datetime_prefix, split_segments


def test_cell_starting_with_dates_splits_into_three_segments():
    cell = ("2026-04-10 09:30 致电确认材料；"
            "2026-04-11 10:00 补充报表；"
            "2026-04-12 15:20 确认时间")
    segments = split_segments(cell)
    assert [segment.text for segment in segments] == [
        "致电确认材料", "补充报表", "确认时间"]
    assert [segment.parsed.occurred_at.strftime("%m-%d %H:%M") for segment in segments] == [
        "04-10 09:30", "04-11 10:00", "04-12 15:20"]
    assert {segment.parsed.precision for segment in segments} == {"minute"}


def test_mid_sentence_date_does_not_split():
    cell = "资料已寄出，预计 2026-12-01 签约。"
    segments = split_segments(cell)
    assert len(segments) == 1
    assert segments[0].parsed is None


def test_day_precision_when_only_a_date_is_present():
    parsed = match_datetime_prefix("2026/3/5")
    assert parsed.precision == "day"
    assert parsed.occurred_at.isoformat() == "2026-03-05T00:00:00+08:00"


def test_chinese_date_and_time():
    parsed = match_datetime_prefix("2026年3月6日 14:05")
    assert parsed.precision == "minute"
    assert parsed.occurred_at.strftime("%Y-%m-%d %H:%M") == "2026-03-06 14:05"


def test_impossible_date_raises():
    with pytest.raises(InvalidDateError):
        match_datetime_prefix("2026-13-45")


def test_split_raises_when_a_boundary_date_is_impossible():
    with pytest.raises(InvalidDateError):
        split_segments("2026-02-30 沟通；2026-03-01 回访")
