"""Run every verification step, capture raw output, redact connection secrets."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "docs" / "checks"
PY = sys.executable

STEPS = [
    ("01-encoding-check", ["scripts/check_encoding.py"]),
    ("02-unit-tests", ["-m", "pytest", "-q", "-m", "not pg"]),
    ("03-pg-tests", ["-m", "pytest", "-q", "-m", "pg"]),
    ("04-dry-run", ["-m", "interaction_mapper.cli", "dry-run",
                    "--csv", "samples/interactions_sample.csv",
                    "--config", "config", "--roster", "stubs/roster_batch.json",
                    "--out", "out/report.json"]),
    ("05-compare-line-by-line", ["scripts/compare_results.py",
                                 "--report", "out/report.json",
                                 "--expected", "samples/expected_results.json"]),
    ("06-pg-import", ["-m", "interaction_mapper.cli", "import",
                      "--csv", "samples/interactions_sample.csv", "--config", "config",
                      "--roster", "stubs/roster_batch.json", "--schema", "it3105_ev",
                      "--recreate", "--out", "out/report_db.json"]),
    ("07-pii-negative-sql", ["scripts/pii_probe.py", "--schema", "it3105_ev"]),
    ("08-reimport-idempotent", ["-m", "interaction_mapper.cli", "import",
                                "--csv", "samples/interactions_sample.csv", "--config", "config",
                                "--roster", "stubs/roster_batch.json", "--schema", "it3105_ev"]),
    ("09-table-counts", ["-m", "interaction_mapper.cli", "counts", "--schema", "it3105_ev"]),
    ("10-drop-schema", ["-m", "interaction_mapper.cli", "drop", "--schema", "it3105_ev"]),
]


def redact(text: str) -> str:
    dsn = os.environ.get("PG16_URL", "")
    if dsn:
        parts = urlsplit(dsn)
        if parts.password:
            text = text.replace(parts.password, "<password>")
        if parts.hostname:
            text = text.replace(parts.hostname, "<db-host>")
        if parts.port:
            text = text.replace(str(parts.port), "<db-port>")
        text = re.sub(r"postgresql\+psycopg://\S+", "<db-dsn>", text)
        text = re.sub(r"postgresql://\S+", "<db-dsn>", text)
    text = text.replace(str(ROOT), "<repo>")
    text = text.replace(str(ROOT.parents[4]), "<workspace>")
    return text


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src")
    env.setdefault("PYTHONIOENCODING", "utf-8")
    failures: list[str] = []
    for name, args in STEPS:
        command = [PY, *args]
        print(f"== {name}: {' '.join(args)}", flush=True)
        proc = subprocess.run(command, cwd=ROOT, env=env, capture_output=True,
                              text=True, encoding="utf-8", errors="replace")
        body = redact(proc.stdout or "")
        err = redact(proc.stderr or "")
        log = OUT_DIR / f"{name}.log"
        log.write_text(
            f"# step: {name}\r\n"
            f"# cwd: <repo>\r\n"
            f"# command: python {' '.join(args)}\r\n"
            f"# EXIT_CODE: {proc.returncode}\r\n"
            f"# ---- stdout ----\r\n{body}\r\n"
            f"# ---- stderr ----\r\n{err}\r\n",
            encoding="utf-8")
        print(f"   exit={proc.returncode} log={log.relative_to(ROOT)}")
        if proc.returncode != 0:
            failures.append(f"{name} exit={proc.returncode}")
    print("\nsummary:")
    for name, _ in STEPS:
        print(f"  {name}: docs/checks/{name}.log")
    if failures:
        print("FAILED: " + "; ".join(failures))
        return 1
    print("ALL STEPS EXIT=0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
