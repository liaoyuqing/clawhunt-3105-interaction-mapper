"""Shared fixtures for the interaction mapper test suite."""

from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def repo_root() -> Path:
    return ROOT


@pytest.fixture(scope="session")
def config_dir() -> Path:
    return ROOT / "config"


@pytest.fixture(scope="session")
def roster_path() -> Path:
    return ROOT / "stubs" / "roster_batch.json"


@pytest.fixture(scope="session")
def sample_csv() -> Path:
    return ROOT / "samples" / "interactions_sample.csv"


@pytest.fixture(scope="session")
def expected_path() -> Path:
    return ROOT / "samples" / "expected_results.json"


@pytest.fixture()
def sample_rows(sample_csv: Path):
    from interaction_mapper.runner import read_source

    _, rows = read_source(sample_csv)
    return rows
