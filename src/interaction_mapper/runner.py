"""Batch runner: read a GB18030 CSV, map every row, de-duplicate the batch."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from .aliases import CANONICAL_FIELDS, build_column_map, row_from_csv
from .config import Roster, SynonymTable, load_roster, load_synonym_table
from .mapper import Mapper
from .models import DUPLICATE_SKIPPED, Issue, RowResult


@dataclass
class SourceRow:
    row_no: int
    values: dict[str, str]


def read_source(path: Path, encoding: str = "gb18030") -> tuple[list[str], list[SourceRow]]:
    with path.open("r", encoding=encoding, newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader)
        column_map = build_column_map(header)
        rows = []
        for index, cells in enumerate(reader, start=2):  # header is line 1
            if not any(cell.strip() for cell in cells):
                continue
            rows.append(SourceRow(row_no=index, values=row_from_csv(column_map, cells)))
    return header, rows


def load_tables(config_dir: Path) -> tuple[SynonymTable, SynonymTable]:
    types = load_synonym_table(config_dir / "interaction_types.yaml")
    tag_synonyms = load_synonym_table(config_dir / "tag_synonyms.yaml")
    return types, tag_synonyms


def build_mapper(config_dir: Path, roster_path: Path) -> Mapper:
    types, tag_synonyms = load_tables(config_dir)
    roster: Roster = load_roster(roster_path)
    return Mapper(roster=roster, types=types, tag_synonyms=tag_synonyms)


def deduplicate(results: list[RowResult]) -> None:
    """Flag every draft whose natural key was already produced in this batch."""

    seen: dict[str, tuple[int, int]] = {}
    for result in results:
        fresh = 0
        for draft in result.interactions:
            previous = seen.get(draft.natural_key)
            if previous is not None:
                draft.stored = "duplicate"
                result.issues.append(Issue(
                    code=DUPLICATE_SKIPPED,
                    message=f"自然键与第 {previous[0]} 行第 {previous[1]} 段重复，本条跳过",
                    source_row_no=result.source_row_no,
                    source_segment_no=draft.source_segment_no,
                    natural_key=draft.natural_key,
                ))
            else:
                seen[draft.natural_key] = (draft.source_row_no, draft.source_segment_no)
                draft.stored = "pending"
                fresh += 1
        if result.status != "failed" and result.interactions and fresh == 0:
            result.status = "duplicate"
        elif result.status != "failed" and fresh:
            result.status = "imported"


def run(csv_path: Path, config_dir: Path, roster_path: Path) -> list[RowResult]:
    mapper = build_mapper(config_dir, roster_path)
    _, rows = read_source(csv_path)
    results = [mapper.map_row(row.row_no, row.values) for row in rows]
    deduplicate(results)
    return results


def run_rows(values: list[dict[str, str]], config_dir: Path,
              roster_path: Path) -> list[RowResult]:
    """In-memory entry used by tests (row numbers follow the given order)."""

    mapper = build_mapper(config_dir, roster_path)
    results = [mapper.map_row(index, row) for index, row in enumerate(values, start=1)]
    deduplicate(results)
    return results


def canonical_fields() -> tuple[str, ...]:
    return CANONICAL_FIELDS
