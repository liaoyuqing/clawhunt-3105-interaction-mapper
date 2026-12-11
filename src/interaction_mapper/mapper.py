"""InteractionRecordMapper: one CSV row -> zero or more interaction drafts."""

from __future__ import annotations

from datetime import date

from .config import Roster, SynonymTable
from .dates import InvalidDateError, Segment, match_datetime_prefix, split_segments
from .models import (
    COMPANY_UNMATCHED,
    CONTACT_UNMATCHED,
    EMPTY_CONTENT,
    INTERACTION_TYPE_UNKNOWN,
    INVALID_DATE,
    MULTI_ENTRY_SPLIT,
    NEXT_FOLLOW_UP_INVALID,
    PII_GUARD_TRIGGERED,
    PII_IN_NOTES,
    STAFF_UNMATCHED,
    TAG_UNKNOWN,
    TEXT_TRUNCATED,
    InteractionDraft,
    Issue,
    RowResult,
)
from .tags import map_tags, split_tag_tokens
from .textnorm import (
    find_pii_residue,
    mask_pii,
    natural_key,
    normalize_text,
    pii_message,
    truncate_content,
)


class Mapper:
    def __init__(self, roster: Roster, types: SynonymTable, tag_synonyms: SynonymTable) -> None:
        self.roster = roster
        self.types = types
        self.tag_synonyms = tag_synonyms

    # -- helpers ---------------------------------------------------------
    def _issue(self, code: str, message: str, row_no: int, segment_no: int = -1) -> Issue:
        return Issue(code=code, message=message, source_row_no=row_no,
                     source_segment_no=segment_no)

    def _clean_cell(self, raw: str, row_no: int, segment_no: int, issues: list[Issue],
                    field_label: str) -> tuple[str, bool, bool]:
        masked, counts = mask_pii(raw)
        if any(counts.values()):
            issues.append(self._issue(PII_IN_NOTES, pii_message(counts, field_label),
                                      row_no, segment_no))
        truncated, was_truncated, _ = truncate_content(masked)
        if was_truncated:
            issues.append(self._issue(
                TEXT_TRUNCATED,
                f"{field_label}原文 {len(masked)} 字，超过 5000 字已截断",
                row_no, segment_no))
        residue = find_pii_residue(truncated)
        if residue:
            issues.append(self._issue(
                PII_GUARD_TRIGGERED,
                f"{field_label}清洗后仍检测到疑似未脱敏号码（{','.join(residue)}），整行拒绝入库",
                row_no, segment_no))
        return truncated, was_truncated, bool(residue)

    @staticmethod
    def _parse_day(value: str) -> date | None:
        parsed = match_datetime_prefix(value.strip())
        return parsed.occurred_at.date() if parsed else None

    # -- main entry ------------------------------------------------------
    def map_row(self, row_no: int, row: dict[str, str]) -> RowResult:
        result = RowResult(source_row_no=row_no)

        company = self.roster.find_company(row.get("company", ""))
        if company is None:
            result.status = "failed"
            result.issues.append(self._issue(
                COMPANY_UNMATCHED,
                f"企业名称 {normalize_text(row.get('company', ''))!r} 未命中会员名册，整行不导入",
                row_no))
            return result
        result.company_match_key = company.match_key

        staff = None
        staff_raw = normalize_text(row.get("staff", ""))
        if staff_raw:
            staff = self.roster.find_staff(staff_raw)
            if staff is None:
                result.issues.append(self._issue(
                    STAFF_UNMATCHED,
                    f"跟进人 {staff_raw!r} 未命中员工目录，跟进人留空",
                    row_no))

        contact = None
        contact_raw = normalize_text(row.get("contact", ""))
        if contact_raw:
            contact = self.roster.find_contact(company.company_id, contact_raw)
            if contact is None:
                result.issues.append(self._issue(
                    CONTACT_UNMATCHED,
                    f"联系人 {contact_raw!r} 未命中该企业联系人，按企业级互动导入",
                    row_no))

        type_raw = normalize_text(row.get("interaction_type", ""))
        interaction_type = self.types.resolve(type_raw) if type_raw else None
        if interaction_type is None:
            result.status = "failed"
            if not type_raw:
                result.issues.append(self._issue(
                    INTERACTION_TYPE_UNKNOWN, "跟进方式为空，无法确定互动类型", row_no))
            else:
                result.issues.append(self._issue(
                    INTERACTION_TYPE_UNKNOWN,
                    f"跟进方式 {type_raw!r} 不在 visit/call/im/meeting/email/event_chat 同义词表内",
                    row_no))

        fallback = None
        date_raw = normalize_text(row.get("date", ""))
        try:
            fallback = match_datetime_prefix(date_raw) if date_raw else None
        except InvalidDateError as exc:
            fallback = None
            result.issues.append(self._issue(INVALID_DATE, str(exc), row_no))
        if fallback is None and not result.error_codes:
            result.issues.append(self._issue(
                INVALID_DATE, f"日期 {date_raw!r} 无法解析", row_no))
        if result.error_codes:
            result.status = "failed"
            return result

        next_follow_up = None
        next_raw = normalize_text(row.get("next_follow_up", ""))
        if next_raw:
            try:
                next_follow_up = self._parse_day(next_raw)
            except InvalidDateError as exc:
                result.issues.append(self._issue(
                    NEXT_FOLLOW_UP_INVALID, f"下次跟进日期无效: {exc}", row_no))
            if next_follow_up is None and not any(
                    issue.code == NEXT_FOLLOW_UP_INVALID for issue in result.issues):
                result.issues.append(self._issue(
                    NEXT_FOLLOW_UP_INVALID, f"下次跟进日期 {next_raw!r} 无法解析", row_no))

        tags: list[str] = []
        tag_tokens = split_tag_tokens(normalize_text(row.get("tags", "")))
        if tag_tokens:
            tags, unknown = map_tags(tag_tokens, self.tag_synonyms.lookup)
            if unknown:
                result.issues.append(self._issue(
                    TAG_UNKNOWN, "未登记的标签按自由标签保留: " + "、".join(unknown), row_no))

        content_raw = row.get("content", "") or ""
        segments: list[Segment]
        try:
            segments = split_segments(content_raw)
        except InvalidDateError as exc:
            result.status = "failed"
            result.issues.append(self._issue(INVALID_DATE, str(exc), row_no))
            return result

        if len(segments) > 1:
            result.issues.append(self._issue(
                MULTI_ENTRY_SPLIT,
                f"跟进内容含 {len(segments)} 段以日期开头的记录，已拆分为 {len(segments)} 条互动",
                row_no))

        next_step = normalize_text(row.get("next_step", "")) or None
        guard_hit = False
        if next_step:
            next_step, _, guarded = self._clean_cell(
                next_step, row_no, -1, result.issues, "下一步计划")
            guard_hit = guard_hit or guarded
        else:
            next_step = None
        attachment_raw = normalize_text(row.get("attachment", ""))
        attachment = attachment_raw or None

        if guard_hit:
            result.status = "failed"
            result.interactions.clear()
            return result
        if result.status == "failed" or interaction_type is None:
            result.status = "failed"
            return result

        empty_segments = 0
        for index, segment in enumerate(segments, start=1):
            content, _, guarded = self._clean_cell(
                segment.text, row_no, index, result.issues, "跟进内容")
            guard_hit = guard_hit or guarded
            if not content:
                empty_segments += 1
                if len(segments) == 1:
                    result.issues.append(self._issue(
                        EMPTY_CONTENT, "跟进内容为空，仍按一条互动导入", row_no, index))

            parsed = segment.parsed or fallback
            occurred_at = parsed.occurred_at
            precision = parsed.precision
            draft = InteractionDraft(
                source_row_no=row_no,
                source_segment_no=index,
                company_id=company.company_id,
                company_match_key=company.match_key,
                contact_id=contact.contact_id if contact else None,
                contact_match_key=contact.match_key if contact else None,
                staff_user_id=staff.staff_user_id if staff else None,
                staff_employee_no=staff.employee_no if staff else None,
                interaction_type=interaction_type,
                occurred_at=occurred_at,
                date_precision=precision,
                content=content,
                tags=list(tags),
                next_step=next_step,
                next_follow_up_on=next_follow_up,
                source_attachment_name=attachment,
                natural_key=natural_key(
                    company.match_key,
                    occurred_at.strftime("%Y-%m-%d"),
                    interaction_type,
                    content,
                ),
            )
            result.interactions.append(draft)

        if guard_hit:
            result.status = "failed"
            result.interactions.clear()
            return result
        if empty_segments and len(segments) > 1:
            result.issues.append(self._issue(
                EMPTY_CONTENT, "拆分后存在空内容片段，空片段按空内容互动导入",
                row_no))
        result.status = "failed" if result.error_codes else "mapped"
        return result
