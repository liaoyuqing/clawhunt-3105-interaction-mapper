"""Real PostgreSQL 16 integration tests (skipped unless PG16_URL is set)."""

from __future__ import annotations

import os
from types import SimpleNamespace

import pytest
from sqlalchemy import text

from interaction_mapper import repository
from interaction_mapper.config import load_roster
from interaction_mapper.report import build_report
from interaction_mapper.runner import build_mapper, run

SCHEMA = "it3105_ci"
ORG = "3e886cc4-276f-5fdd-bd2c-1d780132a09e"
SITE = "c06aaf80-7cd8-5325-95ad-0fb4bac8aa1c"
CREATOR = "b3ffab60-dccd-5e95-a495-76302287ff76"

pytestmark = pytest.mark.pg


@pytest.fixture(scope="module")
def pg():
    dsn = os.environ.get("PG16_URL", "")
    if not dsn:
        pytest.skip("PG16_URL is not set; PostgreSQL integration tests are skipped")
    engine = repository.make_engine(dsn)
    repository.drop_schema(engine, SCHEMA)
    metadata = repository.create_schema(engine, SCHEMA)
    yield SimpleNamespace(engine=engine, metadata=metadata)
    repository.drop_schema(engine, SCHEMA)
    engine.dispose()


@pytest.fixture(scope="module")
def imported(pg, config_dir, roster_path, sample_csv):
    roster = load_roster(roster_path)
    seeded = repository.seed_roster(pg.engine, pg.metadata, roster, ORG, SITE, CREATOR)
    results = run(sample_csv, config_dir, roster_path)
    saved = repository.import_results(pg.engine, pg.metadata, results, ORG, SITE, CREATOR)
    report = build_report(results, source=sample_csv.name)
    return SimpleNamespace(seeded=seeded, saved=saved, results=results, report=report)


def test_schema_is_seeded_from_the_roster_batch(imported):
    assert imported.seeded == {"company": 7, "staff": 4, "contact": 8}


def test_50_interactions_persisted_and_1_duplicate_skipped(pg, imported, sample_csv,
                                                           config_dir, roster_path):
    counts = repository.table_counts(pg.engine, SCHEMA)
    assert counts["interaction"] == 50
    assert imported.saved["interactions_inserted"] == 50
    assert imported.report["summary"]["interactions_duplicate"] == 1
    assert imported.report["summary"]["rows"] == 50


def test_ac1_three_segments_stored_with_split_warning(pg, imported):
    rows = repository.query_interactions(pg.engine, SCHEMA, row_no=44)
    assert len(rows) == 3
    assert [row["source_segment_no"] for row in rows] == [1, 2, 3]
    with pg.engine.connect() as conn:
        count = conn.execute(text(
            f'SELECT count(*) FROM "{SCHEMA}"."interaction_import_issue" '
            "WHERE code = 'MULTI_ENTRY_SPLIT' AND source_row_no = 44")).scalar_one()
    assert count == 1


def test_ac2_originals_are_not_retrievable_from_any_text_column(pg, imported):
    needles = ["330106199203145678", "6222020200112233445",
               "13812345678", "13987654321"]
    assert repository.scan_text_columns(pg.engine, SCHEMA, needles) == []


def test_ac2_masked_values_are_stored(pg, imported):
    rows = repository.query_interactions(pg.engine, SCHEMA, row_no=45)
    content = rows[0]["content"]
    assert "**************5678" in content
    assert "138****5678" in content


def test_ac3_company_unmatched_row_is_not_imported(pg, imported):
    rows = repository.query_interactions(pg.engine, SCHEMA, row_no=43)
    assert rows == []
    with pg.engine.connect() as conn:
        count = conn.execute(text(
            f'SELECT count(*) FROM "{SCHEMA}"."interaction_import_issue" '
            "WHERE code = 'COMPANY_UNMATCHED' AND source_row_no = 43")).scalar_one()
    assert count == 1


def test_ac3_contact_unmatched_is_company_level(pg, imported):
    rows = repository.query_interactions(pg.engine, SCHEMA, row_no=49)
    assert len(rows) == 1
    with pg.engine.connect() as conn:
        contact_id = conn.execute(text(
            f'SELECT contact_id FROM "{SCHEMA}"."interaction" '
            "WHERE source_row_no = 49")).scalar_one()
    assert contact_id is None


def test_duplicate_row_is_not_inserted_twice(pg, imported):
    rows = repository.query_interactions(pg.engine, SCHEMA, row_no=51)
    assert rows == []
    total = repository.table_counts(pg.engine, SCHEMA)["interaction"]
    assert total == 50


def test_reimport_is_idempotent(pg, imported, sample_csv, config_dir, roster_path):
    roster = load_roster(roster_path)
    repository.seed_roster(pg.engine, pg.metadata, roster, ORG, SITE, CREATOR)
    results = run(sample_csv, config_dir, roster_path)
    saved = repository.import_results(pg.engine, pg.metadata, results, ORG, SITE, CREATOR)
    assert saved["interactions_inserted"] == 0
    counts = repository.table_counts(pg.engine, SCHEMA)
    assert counts["interaction"] == 50


def test_content_truncated_to_5000_chars(pg, imported):
    rows = repository.query_interactions(pg.engine, SCHEMA, row_no=47)
    assert len(rows[0]["content"]) == 5000


def test_minute_precision_is_stored_with_offset(pg, imported):
    rows = repository.query_interactions(pg.engine, SCHEMA, row_no=42)
    assert rows[0]["date_precision"] == "minute"
    assert rows[0]["occurred_at"].strftime("%Y-%m-%d %H:%M") == "2026-04-11 16:20"
    assert rows[0]["occurred_at"].utcoffset().total_seconds() == 8 * 3600


def synthetic_row(**overrides: str) -> dict[str, str]:
    row = {
        "date": "2026-05-01",
        "company": "杭州云杉智能科技有限公司",
        "contact": "王磊",
        "interaction_type": "会议",
        "content": "会议沟通开户资料。",
        "staff": "林可",
        "tags": "融资",
        "next_step": "整理资料",
        "next_follow_up": "2026-05-08",
        "attachment": "",
        "notes": "",
    }
    row.update(overrides)
    return row


def test_spaced_fullwidth_and_guarded_pii_never_reach_the_database(pg, config_dir, roster_path):
    schema = "it3105_pii"
    engine = pg.engine
    repository.drop_schema(engine, schema)
    metadata = repository.create_schema(engine, schema)
    try:
        roster = load_roster(roster_path)
        repository.seed_roster(engine, metadata, roster, ORG, SITE, CREATOR)
        mapper = build_mapper(config_dir, roster_path)

        spaced = mapper.map_row(901, synthetic_row(
            content="证件 3301 0619 9203 145678，手机 138-1234-5678，"
                    "备用 １３９８７６５４３２１。"))
        assert spaced.status == "mapped"
        assert "PII_IN_NOTES" in spaced.warning_codes
        repository.import_results(engine, metadata, [spaced], ORG, SITE, CREATOR)

        guarded = mapper.map_row(902, synthetic_row(content="订单号 123456789012，其余正常。"))
        assert guarded.status == "failed"
        assert "PII_GUARD_TRIGGERED" in guarded.error_codes
        assert guarded.interactions == []
        repository.import_results(engine, metadata, [guarded], ORG, SITE, CREATOR)

        needles = ["330106199203145678", "13812345678", "13987654321", "123456789012"]
        assert repository.scan_text_columns(engine, schema, needles) == []
        assert repository.query_interactions(engine, schema, 901)
        assert repository.query_interactions(engine, schema, 902) == []
        with engine.connect() as conn:
            issue_codes = {row[0] for row in conn.execute(text(
                f'SELECT code FROM "{schema}"."interaction_import_issue"')).all()}
        assert "PII_GUARD_TRIGGERED" in issue_codes
    finally:
        repository.drop_schema(engine, schema)
