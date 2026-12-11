"""Tag splitting and synonym mapping tests."""

from __future__ import annotations

from interaction_mapper.tags import map_tags, split_tag_tokens


def test_splits_on_all_documented_separators():
    tokens = split_tag_tokens("融资/政策咨询、招聘，场地；出海")
    assert tokens == ["融资", "政策咨询", "招聘", "场地", "出海"]


def test_maps_synonyms_and_keeps_order():
    synonyms = {"融资": "融资需求", "资金需求": "融资需求", "招聘": "人才招聘"}
    mapped, unknown = map_tags(["资金需求", "招聘", "融资"], synonyms)
    assert mapped == ["融资需求", "人才招聘"]
    assert unknown == []


def test_unknown_tags_are_kept_and_reported():
    mapped, unknown = map_tags(["法律咨询", "融资"], {"融资": "融资需求"})
    assert mapped == ["法律咨询", "融资需求"]
    assert unknown == ["法律咨询"]
