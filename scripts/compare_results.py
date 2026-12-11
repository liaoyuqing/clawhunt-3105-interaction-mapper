"""Line-by-line comparison of a dry-run report against the expected answer file."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from interaction_mapper.report import INTERACTION_FIELDS, compare_rows, project_row


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", required=True)
    parser.add_argument("--expected", required=True)
    args = parser.parse_args(argv)

    report = json.loads(Path(args.report).read_text(encoding="utf-8"))
    expected = json.loads(Path(args.expected).read_text(encoding="utf-8"))
    diffs = compare_rows(report, expected)
    actual = [project_row(row) for row in report["rows"]]
    wanted = [project_row(row) for row in expected["rows"]]
    identical = 0
    for got, want in zip(actual, wanted):
        row_diffs = [line for line in diffs if line.startswith(f"row {want['row_no']} ")]
        if row_diffs:
            print(f"row {want['row_no']:>3} DIFF {len(want['interactions'])} interactions")
        else:
            identical += 1
            fields = 1 + sum(len(item) for item in got["interactions"])
            print(f"row {want['row_no']:>3} OK   {len(got['interactions'])} interactions, "
                  f"{fields} business fields equal")
    print(f"identical_rows={identical}/{len(wanted)}")
    print(f"total_interactions={sum(len(row['interactions']) for row in wanted)}")
    print(f"business_fields_compared={len(INTERACTION_FIELDS)} per interaction "
          f"+ status/company/warnings/errors per row")
    print(f"compare={'PASS' if not diffs else 'FAIL'}")
    for line in diffs[:40]:
        print("  " + line)
    return 0 if not diffs else 1


if __name__ == "__main__":
    sys.exit(main())
