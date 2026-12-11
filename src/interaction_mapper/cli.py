"""Command line entry point for the interaction record mapper."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .report import build_report, compare_rows, project_row
from .runner import read_source, run
from . import repository

DEFAULT_ORG = "3e886cc4-276f-5fdd-bd2c-1d780132a09e"
DEFAULT_SITE = "c06aaf80-7cd8-5325-95ad-0fb4bac8aa1c"
DEFAULT_CREATOR = "b3ffab60-dccd-5e95-a495-76302287ff76"


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def cmd_dry_run(args: argparse.Namespace) -> int:
    results = run(Path(args.csv), Path(args.config), Path(args.roster))
    report = build_report(results, source=Path(args.csv).name)
    if args.out:
        _write_json(Path(args.out), report)
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
    if args.expected:
        expected = json.loads(Path(args.expected).read_text(encoding="utf-8"))
        diffs = compare_rows(report, expected)
        if diffs:
            print(f"compare: {len(diffs)} 处不一致")
            for line in diffs:
                print("  " + line)
            return 1
        print(f"compare: 逐行一致（{len(report['rows'])} 行 / "
              f"{sum(len(row['interactions']) for row in report['rows'])} 条互动）")
    return 0


def _dsn(args: argparse.Namespace) -> str:
    dsn = os.environ.get(args.dsn_env, "")
    if not dsn:
        raise SystemExit(f"环境变量 {args.dsn_env} 未设置")
    return dsn


def cmd_import(args: argparse.Namespace) -> int:
    engine = repository.make_engine(_dsn(args))
    if args.recreate:
        repository.drop_schema(engine, args.schema)
    metadata = repository.create_schema(engine, args.schema)
    from .config import load_roster
    roster = load_roster(Path(args.roster))
    seeded = repository.seed_roster(engine, metadata, roster, args.org, args.site, args.creator)
    results = run(Path(args.csv), Path(args.config), Path(args.roster))
    saved = repository.import_results(engine, metadata, results, args.org, args.site, args.creator)
    report = build_report(results, source=Path(args.csv).name)
    if args.out:
        _write_json(Path(args.out), report)
    counts = repository.table_counts(engine, args.schema)
    summary = {
        "schema": args.schema,
        "seeded": seeded,
        "saved": saved,
        "status": report["summary"]["status"],
        "counts": counts,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def cmd_probe(args: argparse.Namespace) -> int:
    engine = repository.make_engine(_dsn(args))
    findings = repository.scan_text_columns(engine, args.schema, args.needle)
    print(json.dumps({"schema": args.schema, "needles": len(args.needle),
                      "findings": findings}, ensure_ascii=False, indent=2))
    if findings:
        return 1
    print("probe: 全部文本列均未检索到原值（0 命中）")
    return 0


def cmd_counts(args: argparse.Namespace) -> int:
    engine = repository.make_engine(_dsn(args))
    print(json.dumps(repository.table_counts(engine, args.schema), indent=2))
    return 0


def cmd_rows(args: argparse.Namespace) -> int:
    engine = repository.make_engine(_dsn(args))
    rows = repository.query_interactions(engine, args.schema, args.row)
    print(json.dumps(rows, ensure_ascii=False, indent=2, default=str))
    return 0


def cmd_drop(args: argparse.Namespace) -> int:
    engine = repository.make_engine(_dsn(args))
    repository.drop_schema(engine, args.schema)
    print(f"schema {args.schema} dropped")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="interaction_mapper")
    sub = parser.add_subparsers(dest="command", required=True)

    dry = sub.add_parser("dry-run", help="map a CSV and print / save the dry-run report")
    dry.add_argument("--csv", required=True)
    dry.add_argument("--config", default="config")
    dry.add_argument("--roster", default="stubs/roster_batch.json")
    dry.add_argument("--out")
    dry.add_argument("--expected", help="expected_results.json for a line-by-line comparison")
    dry.set_defaults(func=cmd_dry_run)

    imp = sub.add_parser("import", help="map a CSV and persist it into PostgreSQL")
    imp.add_argument("--csv", required=True)
    imp.add_argument("--config", default="config")
    imp.add_argument("--roster", default="stubs/roster_batch.json")
    imp.add_argument("--dsn-env", default="PG16_SCHEMA_URL")
    imp.add_argument("--schema", required=True)
    imp.add_argument("--org", default=DEFAULT_ORG)
    imp.add_argument("--site", default=DEFAULT_SITE)
    imp.add_argument("--creator", default=DEFAULT_CREATOR)
    imp.add_argument("--out")
    imp.add_argument("--recreate", action="store_true")
    imp.set_defaults(func=cmd_import)

    probe = sub.add_parser("probe", help="search every text column for literal values")
    probe.add_argument("--dsn-env", default="PG16_SCHEMA_URL")
    probe.add_argument("--schema", required=True)
    probe.add_argument("--needle", action="append", required=True)
    probe.set_defaults(func=cmd_probe)

    counts = sub.add_parser("counts", help="print table row counts of one schema")
    counts.add_argument("--dsn-env", default="PG16_SCHEMA_URL")
    counts.add_argument("--schema", required=True)
    counts.set_defaults(func=cmd_counts)

    rows = sub.add_parser("rows", help="print stored interactions")
    rows.add_argument("--dsn-env", default="PG16_SCHEMA_URL")
    rows.add_argument("--schema", required=True)
    rows.add_argument("--row", type=int)
    rows.set_defaults(func=cmd_rows)

    drop = sub.add_parser("drop", help="drop one test schema")
    drop.add_argument("--dsn-env", default="PG16_SCHEMA_URL")
    drop.add_argument("--schema", required=True)
    drop.set_defaults(func=cmd_drop)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
