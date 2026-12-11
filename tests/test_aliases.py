"""Column alias mapping tests."""

from __future__ import annotations

import pytest

from interaction_mapper.aliases import CANONICAL_FIELDS, build_column_map, row_from_csv

HEADER = ["日期", "企业名称", "联系人", "跟进方式", "跟进内容", "跟进人",
          "需求标签", "下一步计划", "下次跟进日期", "附件名", "备注"]


def test_primary_header_maps_every_field():
    mapping = build_column_map(HEADER)
    assert set(mapping) == set(CANONICAL_FIELDS)
    assert mapping["date"] == 0 and mapping["notes"] == 10


def test_documented_aliases_map_to_same_fields():
    header = ["拜访日期", "公司名称", "对接人", "沟通方式", "沟通纪要", "客户经理",
              "意向", "下一步", "下次联系日期", "附件名称", "补充说明"]
    mapping = build_column_map(header)
    assert mapping["date"] == 0
    assert mapping["company"] == 1
    assert mapping["contact"] == 2
    assert mapping["interaction_type"] == 3
    assert mapping["content"] == 4
    assert mapping["staff"] == 5
    assert mapping["tags"] == 6
    assert mapping["next_step"] == 7
    assert mapping["next_follow_up"] == 8
    assert mapping["attachment"] == 9
    assert mapping["notes"] == 10


def test_missing_required_column_is_rejected():
    with pytest.raises(ValueError) as excinfo:
        build_column_map(["企业名称", "跟进方式"])
    assert "日期" in str(excinfo.value)


def test_two_columns_for_the_same_field_are_rejected():
    with pytest.raises(ValueError) as excinfo:
        build_column_map(["日期", "拜访日期", "企业名称"])
    assert "多列" in str(excinfo.value)


def test_row_from_csv_projects_canonical_values():
    mapping = build_column_map(HEADER)
    cells = ["2026-03-02", "示例公司", "王磊", "电话", "沟通纪要", "林可",
             "融资", "寄送方案", "2026-03-09", "a.pdf", "备注"]
    row = row_from_csv(mapping, cells)
    assert row["company"] == "示例公司"
    assert row["next_follow_up"] == "2026-03-09"
    assert row["notes"] == "备注"
