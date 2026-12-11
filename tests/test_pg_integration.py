"""Real PostgreSQL 16 integration tests (skipped unless PG16_URL is set)."""

from __future__ import annotations

import os
from types import SimpleNamespace

import pytest
from sqlalchemy import text

from interaction_mapper import repository
from interaction_mapper.config import load_roster
from interaction_mapper.report import build_report
from interaction_mapper.runner import run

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


def test_53_interactions_persisted_and_1_duplicate_skipped(pg, imported, sample_csv,
                                                           config_dir, roster_path):
    counts = repository.table_counts(pg.engine, SCHEMA)
    assert counts["interaction"] == 53
    assert imported.saved["interactions_inserted"] == 53
    assert imported.report["summary"]["interactions_duplicate"] == 1


def test_ac1_three_segments_stored_with_split_warning(pg, imported):
    rows = repository.query_interactions(pg.engine, SCHEMA, row_no=47)
    assert len(rows) == 3
    assert [row["source_segment_no"] for row in rows] == [1, 2, 3]
    with pg.engine.connect() as conn:
        count = conn.execute(text(
            f'SELECT count(*) FROM "{SCHEMA}"."interaction_import_issue" '
            "WHERE code = 'MULTI_ENTRY_SPLIT' AND source_row_no = 47")).scalar_one()
    assert count == 1


def test_ac2_originals_are_not_retrievable_from_any_text_column(pg, imported):
    needles = ["330106199203145678", "6222020200112233445",
               "13812345678", "13987654321"]
    assert repository.scan_text_columns(pg.engine, SCHEMA, needles) == []


def test_ac2_masked_values_are_stored(pg, imported):
    rows = repository.query_interactions(pg.engine, SCHEMA, row_no=48)
    content = rows[0]["content"]
    assert "**************5678" in content
    assert "138****5678" in content


def test_ac3_company_unmatched_row_is_not_imported(pg, imported):
    rows = repository.query_interactions(pg.engine, SCHEMA, row_no=46)
    assert rows == []
    with pg.engine.connect() as conn:
        count = conn.execute(text(
            f'SELECT count(*) FROM "{SCHEMA}"."interaction_import_issue" '
            "WHERE code = 'COMPANY_UNMATCHED' AND source_row_no = 46")).scalar_one()
    assert count == 1


def test_ac3_contact_unmatched_is_company_level(pg, imported):
    rows = repository.query_interactions(pg.engine, SCHEMA, row_no=52)
    assert len(rows) == 1
    with pg.engine.connect() as conn:
        contact_id = conn.execute(text(
            f'SELECT contact_id FROM "{SCHEMA}"."interaction" '
            "WHERE source_row_no = 52")).scalar_one()
    assert contact_id is None


def test_duplicate_row_is_not_inserted_twice(pg, imported):
    rows = repository.query_interactions(pg.engine, SCHEMA, row_no=55)
    assert rows == []
    total = repository.table_counts(pg.engine, SCHEMA)["interaction"]
    assert total == 53


def test_reimport_is_idempotent(pg, imported, sample_csv, config_dir, roster_path):
    roster = load_roster(roster_path)
    repository.seed_roster(pg.engine, pg.metadata, roster, ORG, SITE, CREATOR)
    results = run(sample_csv, config_dir, roster_path)
    saved = repository.import_results(pg.engine, pg.metadata, results, ORG, SITE, CREATOR)
    assert saved["interactions_inserted"] == 0
    counts = repository.table_counts(pg.engine, SCHEMA)
    assert counts["interaction"] == 53


def test_content_truncated_to_5000_chars(pg, imported):
    rows = repository.query_interactions(pg.engine, SCHEMA, row_no=50)
    assert len(rows[0]["content"]) == 5000


def test_minute_precision_is_stored_with_offset(pg, imported):
    rows = repository.query_interactions(pg.engine, SCHEMA, row_no=45)
    assert rows[0]["date_precision"] == "minute"
    assert rows[0]["occurred_at"].strftime("%Y-%m-%d %H:%M") == "2026-04-14 16:20"
    assert rows[0]["occurred_at"].utcoffset().total_seconds() == 8 * 3600
