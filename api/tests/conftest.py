import json
from pathlib import Path

import pytest

from app.parsing import HEADERS

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"


@pytest.fixture
def files():
    return {key: (FIXTURES / f"{key}.csv").read_bytes() for key in HEADERS}


@pytest.fixture
def expected():
    return json.loads((FIXTURES / "expected.json").read_text(encoding="utf-8"))
