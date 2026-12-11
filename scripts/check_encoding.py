"""Verify the sample CSV is really GB18030 encoded and structurally sane."""

from __future__ import annotations

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSV_PATH = ROOT / "samples" / "interactions_sample.csv"


def main() -> int:
    raw = CSV_PATH.read_bytes()
    has_bom = raw.startswith(b"\xef\xbb\xbf")
    try:
        text = raw.decode("gb18030")
        decoded = True
    except UnicodeDecodeError as exc:
        print(f"gb18030_decoded=False error={exc}")
        return 1

    utf8_fails = False
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError:
        utf8_fails = True

    rows = list(csv.reader(text.splitlines()))
    header, data = rows[0], [row for row in rows[1:] if any(cell.strip() for cell in row)]
    widths = sorted({len(row) for row in data})
    max_chars = max(len(cell) for row in data for cell in row)
    cjk = sum(1 for char in text if "\u4e00" <= char <= "\u9fff")
    print(f"file={CSV_PATH.name}")
    print(f"bytes={len(raw)}")
    print(f"utf8_bom={has_bom}")
    print(f"gb18030_decoded={decoded}")
    print(f"utf8_decode_fails={utf8_fails} (proof the file is not UTF-8)")
    print(f"header_columns={len(header)} data_rows={len(data)} row_widths={widths}")
    print(f"max_cell_chars={max_chars} cjk_chars={cjk}")
    ok = decoded and not has_bom and utf8_fails and len(data) >= 50 and widths == [len(header)]
    print(f"encoding_check={'OK' if ok else 'FAILED'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
