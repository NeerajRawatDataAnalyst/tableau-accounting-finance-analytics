import json
import sys
from pathlib import Path

import pytest

PY_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PY_DIR))

import run_pipeline  # noqa: E402

REPO = PY_DIR.parent


@pytest.fixture(scope="session")
def con():
    c = run_pipeline.build(":memory:")
    yield c
    c.close()


@pytest.fixture(scope="session")
def planted():
    return json.loads((REPO / "sample-data" / "planted_signals.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def forecast_inputs(con):
    return run_pipeline.load_forecast_inputs(con)


@pytest.fixture(scope="session")
def metrics(con):
    m, _ = run_pipeline.collect(con)
    return m
