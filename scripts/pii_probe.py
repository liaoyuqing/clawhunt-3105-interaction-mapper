"""Prove masked PII originals are not retrievable from the imported schema.

The needle values are extracted from the sample CSV at runtime and are never
printed: only counts and parameterised SQL are shown.
"""

from __future__ import annotations

import argparse
import csv
import os
import re
import sys
from pathlib import Path

from sqlalchemy import text

from interaction_mapper import repository
from interaction_mapper.textnorm import BANK_CARD, ID_CARD_15, ID_CARD_18, MOBILE

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "samples" / "interactions_sample.csv"
PATTERNS = (ID_CARD_18, ID_CARD_15, BANK_CARD, MOBILE)


def extract_needles() -> list[str]:
    text = SAMPLES.read_bytes().decode("gb18030")
    needles: list[str] = []
    for cell in csv.reader(text.splitlines()).__iter__():
        for value in cell:
            for pattern in PATTERNS:
                for match in pattern.finditer(value):
                    if match.group(0) not in needles:
                        needles.append(match.group(0))
    return needles


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--schema", required=True)
    parser.add_argument("--dsn-env", default="PG16_SCHEMA_URL")
    args = parser.parse_args(argv)

    dsn = os.environ.get(args.dsn_env, "")
    if not dsn:
        print(f"env {args.dsn_env} is not set")
        return 2
    needles = extract_needles()
    engine = repository.make_engine(dsn)
    with engine.connect() as conn:
        columns = conn.execute(text(
            "SELECT count(*) FROM information_schema.columns "
            "WHERE table_schema = :schema AND data_type IN ('text','character varying')"),
            {"schema": args.schema}).scalar_one()
        findings = repository.scan_text_columns(engine, args.schema, needles)
        like_hits = 0
        for needle in needles:
            like_hits += conn.execute(text(
                f'SELECT count(*) FROM "{args.schema}"."interaction" '
                "WHERE content LIKE '%' || :needle || '%'"), {"needle": needle}).scalar_one()
        masked_rows = conn.execute(text(
            f'SELECT count(*) FROM "{args.schema}"."interaction" '
            "WHERE content LIKE '%*****%'")).scalar_one()
        total_rows = conn.execute(text(
            f'SELECT count(*) FROM "{args.schema}"."interaction"')).scalar_one()

    print(f"schema={args.schema}")
    print(f"text_columns_scanned={columns}")
    print(f"needles_extracted_from_sample={len(needles)} (values not printed)")
    print("sql_template=SELECT count(*) FROM <schema>.<table> "
          "WHERE position(:needle in <text_column>) > 0")
    print(f"position_scan_findings={len(findings)}")
    print(f"content_like_hits={like_hits}")
    print(f"masked_star_rows={masked_rows} / total_interaction_rows={total_rows}")
    ok = not findings and like_hits == 0 and masked_rows >= 2
    print(f"pii_probe={'PASS' if ok else 'FAILED'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
