"""Build the fictional GB18030 sample CSV and its expected-answer file."""

from __future__ import annotations

import csv
import json
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_DIR = ROOT / "samples"
CSV_PATH = SAMPLE_DIR / "interactions_sample.csv"
EXPECTED_PATH = SAMPLE_DIR / "expected_results.json"

HEADER = ["跟进日期", "企业名称", "联系人", "跟进方式", "沟通纪要", "客户经理",
          "需求标签", "下一步计划", "下次跟进日期", "附件名", "备注"]

COMPANIES = [
    ("C-1001", "杭州云杉智能科技有限公司", "杭州云杉智能科技"),
    ("C-1002", "宁波蓝港精密制造有限公司", "宁波蓝港精密制造"),
    ("C-1003", "苏州禾木生物医药有限公司", "苏州禾木生物医药"),
    ("C-1004", "合肥星河数据服务有限公司", "合肥星河数据服务"),
    ("C-1005", "上海澄明品牌管理有限公司", "上海澄明品牌管理"),
    ("C-1006", "南京青禾新能源有限公司", "南京青禾新能源"),
    ("C-1007", "成都川行文化传播有限公司", "成都川行文化传播"),
]

CONTACTS = {
    "C-1001": ["王磊", "陈晓芸"],
    "C-1002": ["李国强"],
    "C-1003": ["周颖"],
    "C-1004": ["赵鹏"],
    "C-1005": ["孙倩"],
    "C-1006": ["吴昊"],
    "C-1007": ["何静"],
}

STAFF = [("林可", "E1001"), ("张帆", "E1002"), ("沈亦舟", "E1003"), ("唐宁", "E1004")]

TYPES = [
    ("拜访", "visit"), ("电话", "call"), ("微信", "im"), ("会议", "meeting"),
    ("邮件", "email"), ("活动交流", "event_chat"), ("上门", "visit"),
    ("电联", "call"), ("企业微信", "im"), ("视频会议", "meeting"),
    ("电子邮件", "email"), ("沙龙", "event_chat"),
]

TAGS = [
    ("融资/政策咨询", ["融资需求", "政策申报"]),
    ("招聘、场地", ["人才招聘", "场地合作"]),
    ("数字化，供应链", ["数字化改造", "供应链对接"]),
    ("出海", ["出海服务"]),
    ("政策申报/市场推广", ["政策申报", "市场推广"]),
]

BASE_DAY = date(2026, 3, 2)


def fmt_date(value: date, variant: int) -> str:
    if variant == 0:
        return value.strftime("%Y/%m/%d").replace("/0", "/")
    if variant == 1:
        return value.strftime("%Y.%m.%d")
    return f"{value.year}年{value.month}月{value.day}日"


def interaction(segment: int, itype: str, occurred: str, precision: str,
                company_key: str, contact_key: str | None, staff_no: str | None,
                tags: list[str], next_step: str | None, next_follow_up: str | None,
                attachment: str | None, content: str) -> dict:
    return {
        "segment": segment,
        "interaction_type": itype,
        "occurred_at": occurred,
        "date_precision": precision,
        "company_match_key": company_key,
        "contact_match_key": contact_key,
        "staff_employee_no": staff_no,
        "tags": tags,
        "next_step": next_step,
        "next_follow_up_on": next_follow_up,
        "source_attachment_name": attachment,
        "content": content,
    }


def build() -> tuple[list[dict[str, str]], list[dict]]:
    csv_rows: list[dict[str, str]] = []
    expected: list[dict] = []

    for i in range(1, 45):
        company_no, company_name, company_key = COMPANIES[(i - 1) % 7]
        contact_name = CONTACTS[company_no][i % len(CONTACTS[company_no])]
        staff_name, staff_no = STAFF[(i - 1) % 4]
        type_raw, type_canon = TYPES[(i - 1) % 12]
        tag_raw, tag_expected = TAGS[(i - 1) % 5]
        day = BASE_DAY + timedelta(days=i - 1)
        raw_date = fmt_date(day, i % 3)
        occurred, precision = day.isoformat(), "day"
        if i == 44:
            raw_date = f"{day.isoformat()} 16:20"
            occurred, precision = f"{day.isoformat()}T16:20:00+08:00", "minute"
        next_step = None if i % 4 == 0 else f"下一步 {i}：整理需求清单并回传"
        follow_up = None if i % 2 == 0 else (day + timedelta(days=7)).isoformat()
        attachment = None if i % 3 else f"跟进记录_{i}.pdf"
        content = f"沟通要点 {i}：了解企业经营情况与近期需求。"

        csv_rows.append({
            "跟进日期": raw_date,
            "企业名称": company_name,
            "联系人": contact_name,
            "跟进方式": type_raw,
            "沟通纪要": content,
            "客户经理": staff_name,
            "需求标签": tag_raw,
            "下一步计划": next_step or "",
            "下次跟进日期": follow_up or "",
            "附件名": attachment or "",
            "备注": "来源：会员运营台账",
        })
        expected.append({
            "row_no": i + 1,
            "status": "imported",
            "company_match_key": company_key,
            "warnings": [],
            "errors": [],
            "interactions": [interaction(
                1, type_canon, occurred, precision, company_key,
                contact_name, staff_no, tag_expected, next_step, follow_up,
                attachment, content)],
        })

    # Row 45: unknown company -> hard error, nothing imported.
    csv_rows.append({
        "跟进日期": "2026-04-01", "企业名称": "不存在企业有限公司", "联系人": "刘洋",
        "跟进方式": "电话", "沟通纪要": "电话沟通合作意向。", "客户经理": "林可",
        "需求标签": "融资", "下一步计划": "", "下次跟进日期": "", "附件名": "",
        "备注": "疑似手工录入错误",
    })
    expected.append({
        "row_no": 46, "status": "failed", "company_match_key": None,
        "warnings": [], "errors": ["COMPANY_UNMATCHED"], "interactions": [],
    })

    # Row 46: one cell with three date-started entries -> three interactions.
    split_cell = (
        "2026-04-10 09:30 致电王磊确认融资材料；"
        "2026-04-11 10:00 致电财务补充报表；"
        "2026-04-12 15:20 致电确认路演时间"
    )
    csv_rows.append({
        "跟进日期": "2026-04-12", "企业名称": "杭州云杉智能科技有限公司",
        "联系人": "王磊", "跟进方式": "电话", "沟通纪要": split_cell,
        "客户经理": "林可", "需求标签": "融资", "下一步计划": "",
        "下次跟进日期": "", "附件名": "", "备注": "两次电话一次回访合并记录",
    })
    expected.append({
        "row_no": 47, "status": "imported", "company_match_key": "杭州云杉智能科技",
        "warnings": ["MULTI_ENTRY_SPLIT"], "errors": [],
        "interactions": [
            interaction(1, "call", "2026-04-10T09:30:00+08:00", "minute",
                        "杭州云杉智能科技", "王磊", "E1001", ["融资需求"], None, None, None,
                        "致电王磊确认融资材料"),
            interaction(2, "call", "2026-04-11T10:00:00+08:00", "minute",
                        "杭州云杉智能科技", "王磊", "E1001", ["融资需求"], None, None, None,
                        "致电财务补充报表"),
            interaction(3, "call", "2026-04-12T15:20:00+08:00", "minute",
                        "杭州云杉智能科技", "王磊", "E1001", ["融资需求"], None, None, None,
                        "致电确认路演时间"),
        ],
    })

    # Row 47: id card + mobile in the notes cell.
    id_cell = "王磊身份证 330106199203145678，手机 13812345678，用于开户材料核对。"
    csv_rows.append({
        "跟进日期": "2026-04-13", "企业名称": "杭州云杉智能科技有限公司",
        "联系人": "王磊", "跟进方式": "会议", "沟通纪要": id_cell,
        "客户经理": "张帆", "需求标签": "融资", "下一步计划": "核对开户资料",
        "下次跟进日期": "2026-04-20", "附件名": "开户资料清单.pdf", "备注": "",
    })
    expected.append({
        "row_no": 48, "status": "imported", "company_match_key": "杭州云杉智能科技",
        "warnings": ["PII_IN_NOTES"], "errors": [],
        "interactions": [interaction(
            1, "meeting", "2026-04-13", "day", "杭州云杉智能科技", "王磊", "E1002",
            ["融资需求"], "核对开户资料", "2026-04-20", "开户资料清单.pdf",
            "王磊身份证 **************5678，手机 138****5678，用于开户材料核对。")],
    })

    # Row 48: bank card + mobile.
    bank_cell = "收款账户 6222020200112233445，联系人电话 13987654321。"
    csv_rows.append({
        "跟进日期": "2026-04-14", "企业名称": "宁波蓝港精密制造有限公司",
        "联系人": "李国强", "跟进方式": "邮件", "沟通纪要": bank_cell,
        "客户经理": "沈亦舟", "需求标签": "政策申报", "下一步计划": "财务确认账号",
        "下次跟进日期": "2026-04-21", "附件名": "收款账户说明.pdf", "备注": "",
    })
    expected.append({
        "row_no": 49, "status": "imported", "company_match_key": "宁波蓝港精密制造",
        "warnings": ["PII_IN_NOTES"], "errors": [],
        "interactions": [interaction(
            1, "email", "2026-04-14", "day", "宁波蓝港精密制造", "李国强", "E1003",
            ["政策申报"], "财务确认账号", "2026-04-21", "收款账户说明.pdf",
            "收款账户 ***************3445，联系人电话 139****4321。")],
    })

    # Row 49: 5206 characters -> truncated to 5000 with a warning.
    long_content = "长文本纪要：" + "明" * 5200
    csv_rows.append({
        "跟进日期": "2026-04-15", "企业名称": "苏州禾木生物医药有限公司",
        "联系人": "周颖", "跟进方式": "拜访", "沟通纪要": long_content,
        "客户经理": "唐宁", "需求标签": "人才招聘", "下一步计划": "",
        "下次跟进日期": "", "附件名": "", "备注": "现场走访纪要"
    })
    expected.append({
        "row_no": 50, "status": "imported", "company_match_key": "苏州禾木生物医药",
        "warnings": ["TEXT_TRUNCATED"], "errors": [],
        "interactions": [interaction(
            1, "visit", "2026-04-15", "day", "苏州禾木生物医药", "周颖", "E1004",
            ["人才招聘"], None, None, None, long_content[:5000])],
    })

    # Row 50: staff name outside the employee directory.
    csv_rows.append({
        "跟进日期": "2026-04-16", "企业名称": "苏州禾木生物医药有限公司",
        "联系人": "周颖", "跟进方式": "拜访", "沟通纪要": "与周颖沟通年度服务续签。",
        "客户经理": "外部顾问甲", "需求标签": "场地", "下一步计划": "发出续签方案",
        "下次跟进日期": "2026-04-23", "附件名": "", "备注": "",
    })
    expected.append({
        "row_no": 51, "status": "imported", "company_match_key": "苏州禾木生物医药",
        "warnings": ["STAFF_UNMATCHED"], "errors": [],
        "interactions": [interaction(
            1, "visit", "2026-04-16", "day", "苏州禾木生物医药", "周颖", None,
            ["场地合作"], "发出续签方案", "2026-04-23", None,
            "与周颖沟通年度服务续签。")],
    })

    # Row 51: contact outside the roster -> company-level interaction.
    csv_rows.append({
        "跟进日期": "2026-04-17", "企业名称": "宁波蓝港精密制造有限公司",
        "联系人": "郑一凡", "跟进方式": "电话", "沟通纪要": "电话沟通新产线进度。",
        "客户经理": "张帆", "需求标签": "供应链", "下一步计划": "预约现场看线",
        "下次跟进日期": "2026-04-24", "附件名": "", "备注": "联系人未在名册",
    })
    expected.append({
        "row_no": 52, "status": "imported", "company_match_key": "宁波蓝港精密制造",
        "warnings": ["CONTACT_UNMATCHED"], "errors": [],
        "interactions": [interaction(
            1, "call", "2026-04-17", "day", "宁波蓝港精密制造", None, "E1002",
            ["供应链对接"], "预约现场看线", "2026-04-24", None,
            "电话沟通新产线进度。")],
    })

    # Row 52: tag synonyms plus one unknown tag kept as a free tag.
    csv_rows.append({
        "跟进日期": "2026-04-18", "企业名称": "合肥星河数据服务有限公司",
        "联系人": "赵鹏", "跟进方式": "会议", "沟通纪要": "会议梳理申报与法律需求。",
        "客户经理": "沈亦舟", "需求标签": "融资/高企申报、法律咨询",
        "下一步计划": "整理申报清单", "下次跟进日期": "2026-04-25",
        "附件名": "需求梳理表.pdf", "备注": "法务需求待评估",
    })
    expected.append({
        "row_no": 53, "status": "imported", "company_match_key": "合肥星河数据服务",
        "warnings": ["TAG_UNKNOWN"], "errors": [],
        "interactions": [interaction(
            1, "meeting", "2026-04-18", "day", "合肥星河数据服务", "赵鹏", "E1003",
            ["融资需求", "政策申报", "法律咨询"], "整理申报清单", "2026-04-25",
            "需求梳理表.pdf", "会议梳理申报与法律需求。")],
    })

    # Row 53: impossible date -> hard error.
    csv_rows.append({
        "跟进日期": "2026-13-45", "企业名称": "上海澄明品牌管理有限公司",
        "联系人": "孙倩", "跟进方式": "电话", "沟通纪要": "电话沟通品牌活动排期。",
        "客户经理": "唐宁", "需求标签": "市场合作", "下一步计划": "",
        "下次跟进日期": "", "附件名": "", "备注": "日期待补",
    })
    expected.append({
        "row_no": 54, "status": "failed", "company_match_key": "上海澄明品牌管理",
        "warnings": [], "errors": ["INVALID_DATE"], "interactions": [],
    })

    # Row 54: exact duplicate of row 44 -> natural-key duplicate.
    duplicate = csv_rows[43].copy()
    csv_rows.append(duplicate)
    duplicate_interaction = dict(expected[43]["interactions"][0])
    expected.append({
        "row_no": 55,
        "status": "duplicate",
        "company_match_key": expected[43]["company_match_key"],
        "warnings": ["DUPLICATE_SKIPPED"],
        "errors": [],
        "interactions": [duplicate_interaction],
    })
    return csv_rows, expected


def main() -> None:
    rows, expected = build()
    SAMPLE_DIR.mkdir(parents=True, exist_ok=True)
    with CSV_PATH.open("w", encoding="gb18030", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=HEADER)
        writer.writeheader()
        writer.writerows(rows)
    payload = {
        "sample": CSV_PATH.name,
        "encoding": "gb18030",
        "row_count": len(rows),
        "rows": expected,
    }
    EXPECTED_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"csv rows: {len(rows)}; expected rows: {len(expected)}")


if __name__ == "__main__":
    main()
