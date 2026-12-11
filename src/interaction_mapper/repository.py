"""PostgreSQL persistence for mapped interactions (SQLAlchemy 2 Core)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    MetaData,
    Table,
    Text,
    UniqueConstraint,
    create_engine,
    func,
    select,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID, insert as pg_insert
from sqlalchemy.engine import Connection, Engine

from .config import Roster
from .models import (
    CONTENT_MAX_CHARS,
    DATE_PRECISIONS,
    INTERACTION_TYPES,
    PII_GUARD_TRIGGERED,
    Issue,
    RowResult,
)
from .textnorm import find_pii_residue

TABLES = ("interaction_import_issue", "interaction", "contact", "staff", "company")


def build_metadata(schema: str) -> MetaData:
    metadata = MetaData(schema=schema)

    Table(
        "company", metadata,
        Column("company_id", UUID(as_uuid=False), primary_key=True,
               server_default=text("gen_random_uuid()")),
        Column("org_id", UUID(as_uuid=False), nullable=False),
        Column("site_id", UUID(as_uuid=False), nullable=False),
        Column("company_no", Text, nullable=False),
        Column("name", Text, nullable=False),
        Column("match_key", Text, nullable=False),
        Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
        Column("created_by", UUID(as_uuid=False), nullable=False),
        Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
        Column("deleted_at", DateTime(timezone=True)),
        UniqueConstraint("org_id", "company_no", name="uq_company_org_no"),
    )

    Table(
        "staff", metadata,
        Column("staff_user_id", UUID(as_uuid=False), primary_key=True,
               server_default=text("gen_random_uuid()")),
        Column("org_id", UUID(as_uuid=False), nullable=False),
        Column("site_id", UUID(as_uuid=False), nullable=False),
        Column("employee_no", Text, nullable=False),
        Column("name", Text, nullable=False),
        Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
        Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
        UniqueConstraint("org_id", "employee_no", name="uq_staff_org_no"),
    )

    Table(
        "contact", metadata,
        Column("contact_id", UUID(as_uuid=False), primary_key=True,
               server_default=text("gen_random_uuid()")),
        Column("org_id", UUID(as_uuid=False), nullable=False),
        Column("site_id", UUID(as_uuid=False), nullable=False),
        Column("company_id", UUID(as_uuid=False),
               ForeignKey("company.company_id"), nullable=False),
        Column("contact_no", Text, nullable=False),
        Column("name", Text, nullable=False),
        Column("match_key", Text, nullable=False),
        Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
        Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
        UniqueConstraint("org_id", "contact_no", name="uq_contact_org_no"),
    )

    Table(
        "interaction", metadata,
        Column("interaction_id", UUID(as_uuid=False), primary_key=True,
               server_default=text("gen_random_uuid()")),
        Column("org_id", UUID(as_uuid=False), nullable=False),
        Column("site_id", UUID(as_uuid=False), nullable=False),
        Column("company_id", UUID(as_uuid=False),
               ForeignKey("company.company_id"), nullable=False),
        Column("contact_id", UUID(as_uuid=False), ForeignKey("contact.contact_id")),
        Column("staff_user_id", UUID(as_uuid=False), ForeignKey("staff.staff_user_id")),
        Column("interaction_type", Text, nullable=False),
        Column("occurred_at", DateTime(timezone=True), nullable=False),
        Column("date_precision", Text, nullable=False),
        Column("content", Text, nullable=False),
        Column("tags", ARRAY(Text), nullable=False, server_default=text("'{}'::text[]")),
        Column("next_step", Text),
        Column("next_follow_up_on", Date),
        Column("source_attachment_name", Text),
        Column("natural_key", Text, nullable=False),
        Column("source_row_no", Integer, nullable=False),
        Column("source_segment_no", Integer, nullable=False),
        Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
        Column("created_by", UUID(as_uuid=False), nullable=False),
        Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
        Column("deleted_at", DateTime(timezone=True)),
        UniqueConstraint("org_id", "natural_key", name="uq_interaction_org_natural_key"),
        CheckConstraint(
            "interaction_type IN (" + ",".join(f"'{item}'" for item in INTERACTION_TYPES) + ")",
            name="ck_interaction_type"),
        CheckConstraint(
            "date_precision IN (" + ",".join(f"'{item}'" for item in DATE_PRECISIONS) + ")",
            name="ck_interaction_date_precision"),
        CheckConstraint(f"char_length(content) <= {CONTENT_MAX_CHARS}",
                        name="ck_interaction_content_length"),
    )

    Table(
        "interaction_import_issue", metadata,
        Column("issue_id", UUID(as_uuid=False), primary_key=True,
               server_default=text("gen_random_uuid()")),
        Column("org_id", UUID(as_uuid=False), nullable=False),
        Column("site_id", UUID(as_uuid=False), nullable=False),
        Column("code", Text, nullable=False),
        Column("severity", Text, nullable=False),
        Column("message", Text, nullable=False),
        Column("source_row_no", Integer, nullable=False),
        Column("source_segment_no", Integer, nullable=False),
        Column("natural_key", Text),
        Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
        UniqueConstraint("org_id", "code", "source_row_no", "source_segment_no", "message",
                         name="uq_issue_org_row_code"),
    )
    return metadata


def make_engine(dsn: str) -> Engine:
    return create_engine(dsn, pool_pre_ping=True)


def create_schema(engine: Engine, schema: str) -> MetaData:
    metadata = build_metadata(schema)
    with engine.begin() as conn:
        conn.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{schema}"'))
    metadata.create_all(engine, checkfirst=True)
    return metadata


def drop_schema(engine: Engine, schema: str) -> None:
    with engine.begin() as conn:
        conn.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))


def seed_roster(engine: Engine, metadata: MetaData, roster: Roster,
                org_id: str, site_id: str, created_by: str) -> dict[str, int]:
    schema = metadata.schema
    counts: dict[str, int] = {}
    with engine.begin() as conn:
        company_table = metadata.tables[f"{schema}.company"]
        staff_table = metadata.tables[f"{schema}.staff"]
        contact_table = metadata.tables[f"{schema}.contact"]
        for company in roster.companies:
            stmt = pg_insert(company_table).values(
                company_id=company.company_id, org_id=org_id, site_id=site_id,
                company_no=company.match_key, name=company.name,
                match_key=company.match_key, created_by=created_by,
            ).on_conflict_do_nothing(index_elements=["company_id"])
            conn.execute(stmt)
        for person in roster.staff:
            stmt = pg_insert(staff_table).values(
                staff_user_id=person.staff_user_id, org_id=org_id, site_id=site_id,
                employee_no=person.employee_no, name=person.name,
            ).on_conflict_do_nothing(index_elements=["staff_user_id"])
            conn.execute(stmt)
        for contact in roster.contacts:
            stmt = pg_insert(contact_table).values(
                contact_id=contact.contact_id, org_id=org_id, site_id=site_id,
                company_id=contact.company_id, contact_no=contact.match_key,
                name=contact.name, match_key=contact.match_key,
            ).on_conflict_do_nothing(index_elements=["contact_id"])
            conn.execute(stmt)
        counts["company"] = conn.execute(
            select(func.count()).select_from(company_table)).scalar_one()
        counts["staff"] = conn.execute(
            select(func.count()).select_from(staff_table)).scalar_one()
        counts["contact"] = conn.execute(
            select(func.count()).select_from(contact_table)).scalar_one()
    return counts


def import_results(engine: Engine, metadata: MetaData, results: list[RowResult],
                   org_id: str, site_id: str, created_by: str) -> dict[str, int]:
    schema = metadata.schema
    interaction_table = metadata.tables[f"{schema}.interaction"]
    issue_table = metadata.tables[f"{schema}.interaction_import_issue"]
    inserted = 0
    issues_inserted = 0
    with engine.begin() as conn:
        for result in results:
            for draft in result.interactions:
                if draft.stored != "pending":
                    continue
                residue = (find_pii_residue(draft.content)
                           + find_pii_residue(draft.next_step or ""))
                if residue:
                    draft.stored = "rejected"
                    result.issues.append(Issue(
                        code=PII_GUARD_TRIGGERED,
                        message="写库前守卫拦截：正文或下一步计划仍含疑似未脱敏号码，本条不写入",
                        source_row_no=draft.source_row_no,
                        source_segment_no=draft.source_segment_no,
                        natural_key=draft.natural_key,
                    ))
                    continue
                stmt = pg_insert(interaction_table).values(
                    org_id=org_id, site_id=site_id, company_id=draft.company_id,
                    contact_id=draft.contact_id, staff_user_id=draft.staff_user_id,
                    interaction_type=draft.interaction_type,
                    occurred_at=draft.occurred_at, date_precision=draft.date_precision,
                    content=draft.content, tags=list(draft.tags), next_step=draft.next_step,
                    next_follow_up_on=draft.next_follow_up_on,
                    source_attachment_name=draft.source_attachment_name,
                    natural_key=draft.natural_key,
                    source_row_no=draft.source_row_no,
                    source_segment_no=draft.source_segment_no,
                    created_by=created_by,
                ).on_conflict_do_nothing(
                    index_elements=["org_id", "natural_key"]
                ).returning(interaction_table.c.interaction_id)
                new_id = conn.execute(stmt).scalar_one_or_none()
                draft.stored = "inserted" if new_id else "duplicate"
                inserted += 1 if new_id else 0
            for issue in result.issues:
                stmt = pg_insert(issue_table).values(
                    org_id=org_id, site_id=site_id, code=issue.code,
                    severity=issue.severity, message=issue.message,
                    source_row_no=issue.source_row_no,
                    source_segment_no=issue.source_segment_no,
                    natural_key=issue.natural_key,
                ).on_conflict_do_nothing(
                    index_elements=["org_id", "code", "source_row_no",
                                    "source_segment_no", "message"]
                ).returning(issue_table.c.issue_id)
                issues_inserted += 1 if conn.execute(stmt).scalar_one_or_none() else 0
    return {"interactions_inserted": inserted, "issues_inserted": issues_inserted}


def table_counts(engine: Engine, schema: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    with engine.connect() as conn:
        for table in TABLES:
            counts[table] = conn.execute(
                text(f'SELECT count(*) FROM "{schema}"."{table}"')).scalar_one()
    return counts


def scan_text_columns(engine: Engine, schema: str, needles: list[str]) -> list[dict[str, Any]]:
    """Return every text column that contains one of the given literal needles."""

    findings: list[dict[str, Any]] = []
    with engine.connect() as conn:
        columns = conn.execute(text(
            "SELECT table_name, column_name FROM information_schema.columns "
            "WHERE table_schema = :schema AND data_type IN ('text','character varying') "
            "ORDER BY table_name, ordinal_position"), {"schema": schema}).all()
        for table_name, column_name in columns:
            for needle in needles:
                count = conn.execute(text(
                    f'SELECT count(*) FROM "{schema}"."{table_name}" '
                    f'WHERE position(:needle in "{column_name}") > 0'),
                    {"needle": needle}).scalar_one()
                if count:
                    findings.append({"table": table_name, "column": column_name,
                                     "needle": needle, "rows": int(count)})
    return findings


def query_interactions(engine: Engine, schema: str, row_no: int | None = None) -> list[dict[str, Any]]:
    query = (
        f'SELECT source_row_no, source_segment_no, interaction_type, occurred_at, '
        f'date_precision, content, tags, natural_key FROM "{schema}"."interaction"'
    )
    params: dict[str, Any] = {}
    if row_no is not None:
        query += " WHERE source_row_no = :row_no"
        params["row_no"] = row_no
    query += " ORDER BY source_row_no, source_segment_no"
    with engine.connect() as conn:
        return [dict(row._mapping) for row in conn.execute(text(query), params).all()]
