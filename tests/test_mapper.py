"""Mapper behaviour and AC-oriented tests."""

from __future__ import annotations

import json

import pytest

from interaction_mapper.report import build_report, compare_rows
from interaction_mapper.runner import build_mapper, run


def base_row(**overrides: str) -> dict[str, str]:
    row = {
        "date": "2026-03-02",
        "company": "杭州云杉智能科技有限公司",
        "contact": "王磊",
        "interaction_type": "电话",
        "content": "电话沟通年度合作。",
        "staff": "林可",
        "tags": "融资",
        "next_step": "寄送方案",
        "next_follow_up": "2026-03-09",
        "attachment": "记录.pdf",
        "notes": "",
    }
    row.update(overrides)
    return row


def test_type_synonyms_map_to_enum(config_dir, roster_path):
    mapper = build_mapper(config_dir, roster_path)
    cases = {"上门": "visit", "电联": "call", "企业微信": "im",
             "视频会议": "meeting", "电子邮件": "email", "沙龙": "event_chat"}
    for raw, expected in cases.items():
        result = mapper.map_row(1, base_row(interaction_type=raw))
        assert result.status == "mapped"
        assert result.interactions[0].interaction_type == expected


def test_unknown_company_is_a_hard_error(config_dir, roster_path):
    mapper = build_mapper(config_dir, roster_path)
    result = mapper.map_row(1, base_row(company="不存在企业有限公司"))
    assert result.status == "failed"
    assert result.error_codes == ["COMPANY_UNMATCHED"]
    assert result.interactions == []


def test_unmatched_contact_becomes_company_level(config_dir, roster_path):
    mapper = build_mapper(config_dir, roster_path)
    result = mapper.map_row(1, base_row(contact="郑一凡"))
    assert result.status == "mapped"
    assert result.warning_codes == ["CONTACT_UNMATCHED"]
    draft = result.interactions[0]
    assert draft.contact_id is None
    assert draft.company_id == "812657f4-dd64-5d5d-b000-2942a89befc5"


def test_unmatched_staff_keeps_row(config_dir, roster_path):
    mapper = build_mapper(config_dir, roster_path)
    result = mapper.map_row(1, base_row(staff="外部顾问甲"))
    assert result.warning_codes == ["STAFF_UNMATCHED"]
    assert result.interactions[0].staff_user_id is None


def test_invalid_date_fails_the_row(config_dir, roster_path):
    mapper = build_mapper(config_dir, roster_path)
    result = mapper.map_row(1, base_row(date="2026-13-45"))
    assert result.status == "failed"
    assert result.error_codes == ["INVALID_DATE"]


def test_empty_interaction_type_fails_the_row(config_dir, roster_path):
    mapper = build_mapper(config_dir, roster_path)
    result = mapper.map_row(1, base_row(interaction_type=""))
    assert result.status == "failed"
    assert result.error_codes == ["INTERACTION_TYPE_UNKNOWN"]


def test_multi_entry_split_produces_three_interactions(config_dir, roster_path):
    mapper = build_mapper(config_dir, roster_path)
    cell = ("2026-04-10 09:30 致电确认材料；"
            "2026-04-11 10:00 补充报表；"
            "2026-04-12 15:20 确认时间")
    result = mapper.map_row(1, base_row(content=cell))
    assert len(result.interactions) == 3
    assert result.warning_codes == ["MULTI_ENTRY_SPLIT"]
    assert [draft.source_segment_no for draft in result.interactions] == [1, 2, 3]
    assert {draft.date_precision for draft in result.interactions} == {"minute"}


def test_invalid_next_follow_up_warns_but_keeps_row(config_dir, roster_path):
    mapper = build_mapper(config_dir, roster_path)
    result = mapper.map_row(1, base_row(next_follow_up="下周三"))
    assert result.status == "mapped"
    assert "NEXT_FOLLOW_UP_INVALID" in result.warning_codes
    assert result.interactions[0].next_follow_up_on is None


def test_sample_matches_expected_answer_file(config_dir, roster_path, sample_csv,
                                             expected_path):
    results = run(sample_csv, config_dir, roster_path)
    report = build_report(results, source=sample_csv.name)
    expected = json.loads(expected_path.read_text(encoding="utf-8"))
    assert report["summary"]["rows"] == 50
    assert compare_rows(report, expected) == []


def test_pii_guard_rejects_row_with_residual_number(config_dir, roster_path):
    mapper = build_mapper(config_dir, roster_path)
    result = mapper.map_row(1, base_row(content="订单号 123456789012，其余沟通正常。"))
    assert result.status == "failed"
    assert "PII_GUARD_TRIGGERED" in result.error_codes
    assert result.interactions == []


def test_report_never_contains_raw_pii(config_dir, roster_path, sample_csv):
    results = run(sample_csv, config_dir, roster_path)
    payload = json.dumps(build_report(results, source=sample_csv.name),
                         ensure_ascii=False)
    for raw in ("330106199203145678", "6222020200112233445",
                "13812345678", "13987654321"):
        assert raw not in payload
    assert "**************5678" in payload
    assert "138****5678" in payload
