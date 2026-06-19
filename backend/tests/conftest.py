import asyncio
import os
import sys

import pytest

# Ensure backend/ is on path so imports work from tests/
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# Set a dummy DB path so database.py doesn't try to create /data/
os.environ.setdefault("DB_PATH", ":memory:")
os.environ.setdefault("ANTHROPIC_API_KEY", "test-key")


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()
