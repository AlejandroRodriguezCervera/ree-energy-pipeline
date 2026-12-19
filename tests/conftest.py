from __future__ import annotations

import json
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures" / "raw"


@pytest.fixture
def fixtures_dir() -> Path:
    return FIXTURES


@pytest.fixture
def prices_payload() -> dict:
    path = next((FIXTURES / "market_prices").glob("*.json"))
    return json.loads(path.read_text())["payload"]
