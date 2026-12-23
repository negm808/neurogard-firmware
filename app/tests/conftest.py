import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from database.db import init_db  # noqa: E402

DATA = Path(__file__).resolve().parent / "data"


def pytest_configure(config):
    config.addinivalue_line("markers", "model: needs downloaded STT/TTS weights (pytest -m model)")
    config.addinivalue_line("markers", "hardware: needs physical devices; set HARDWARE_TESTS=1")


def pytest_collection_modifyitems(config, items):
    if os.getenv("HARDWARE_TESTS") == "1":
        return
    skip = pytest.mark.skip(reason="physical hardware test; set HARDWARE_TESTS=1 with devices connected")
    for item in items:
        if "hardware" in item.keywords:
            item.add_marker(skip)


@pytest.fixture(autouse=True)
def fresh_db():
    init_db(":memory:")
    yield
