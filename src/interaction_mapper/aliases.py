"""Source column aliases and CSV header mapping."""

from __future__ import annotations

from .textnorm import normalize_text

CANONICAL_FIELDS = (
    "date",
    "company",
    "contact",
    "interaction_type",
    "content",
    "staff",
    "tags",
    "next_step",
    "next_follow_up",
    "attachment",
    "notes",
)

ALIASES: dict[str, tuple[str, ...]] = {
    "date": ("日期", "跟进日期", "拜访日期", "沟通时间", "沟通日期", "会谈日期"),
    "company": ("企业名称", "公司名称", "企业", "会员企业", "客户名称", "公司"),
    "contact": ("联系人", "对接人", "联系人姓名", "来访人"),
    "interaction_type": ("跟进方式", "沟通方式", "方式", "跟进类型", "互动方式"),
    "content": ("跟进内容", "沟通纪要", "情况说明", "纪要", "内容", "互动内容"),
    "staff": ("跟进人", "员工", "客户经理", "业务员", "负责人"),
    "tags": ("需求标签", "需求", "意向", "商机", "标签", "业务标签"),
    "next_step": ("下一步计划", "下一步", "后续计划", "下一步动作"),
    "next_follow_up": ("下次跟进日期", "下次跟进", "下次联系日期", "下次沟通日期"),
    "attachment": ("附件名", "附件", "附件名称", "文件名"),
    "notes": ("备注", "说明", "补充说明"),
}

REQUIRED_FIELDS = ("date", "company")
FIELD_LABELS = {"date": "日期", "company": "企业名称"}


def _header_key(value: str) -> str:
    return normalize_text(value).lower().replace(" ", "").replace("（", "(").replace("）", ")")


def build_column_map(header: list[str]) -> dict[str, int]:
    """Map canonical field name -> column index, honouring every documented alias."""

    known: dict[str, str] = {}
    for field, names in ALIASES.items():
        for alias in names:
            key = _header_key(alias)
            previous = known.get(key)
            if previous is not None and previous != field:
                raise ValueError(f"列别名冲突: {alias!r} -> {previous} / {field}")
            known[key] = field

    mapping: dict[str, int] = {}
    for index, name in enumerate(header):
        field = known.get(_header_key(name))
        if field is None:
            continue
        if field in mapping:
            raise ValueError(f"同一规范字段映射到多列: {field}")
        mapping[field] = index

    missing = [field for field in REQUIRED_FIELDS if field not in mapping]
    if missing:
        raise ValueError(
            "CSV 缺少必填列: " + ", ".join(f"{FIELD_LABELS[f]}({f})" for f in missing))
    return mapping


def row_from_csv(column_map: dict[str, int], cells: list[str]) -> dict[str, str]:
    def value(field: str) -> str:
        index = column_map.get(field)
        if index is None or index >= len(cells):
            return ""
        return cells[index] or ""

    return {field: value(field) for field in CANONICAL_FIELDS}
