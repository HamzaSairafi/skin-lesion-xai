import json
from pathlib import Path

import pytest


@pytest.fixture(scope="session")
def contract():
    path = (
        Path(__file__).resolve().parents[2]
        / "specs/001-lesioncam-research-app/contracts/openapi.json"
    )
    return json.loads(path.read_text(encoding="utf-8"))
