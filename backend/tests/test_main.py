import asyncio
import os
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

# Patch DB_PATH before importing main so it uses :memory:
os.environ["DB_PATH"] = ":memory:"
os.environ.setdefault("SHADOWCURSOR_API_KEY", "")  # disable auth in tests


@pytest.mark.asyncio
async def test_health_endpoint():
    with (
        patch("main.monitor_repo", new=AsyncMock()),
        patch("main.process_commits", new=AsyncMock()),
        patch("main._broadcast", new=AsyncMock()),
        patch("main.retry_failed_reverts", new=AsyncMock()),
    ):
        from main import app
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "healthy"


@pytest.mark.asyncio
async def test_get_config_default():
    with (
        patch("main.monitor_repo", new=AsyncMock()),
        patch("main.process_commits", new=AsyncMock()),
        patch("main._broadcast", new=AsyncMock()),
        patch("main.retry_failed_reverts", new=AsyncMock()),
    ):
        from main import app
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/config")
    assert resp.status_code == 200
    data = resp.json()
    assert "threshold" in data
    assert "static_weight" in data


@pytest.mark.asyncio
async def test_hook_validates_sha():
    with (
        patch("main.monitor_repo", new=AsyncMock()),
        patch("main.process_commits", new=AsyncMock()),
        patch("main._broadcast", new=AsyncMock()),
        patch("main.retry_failed_reverts", new=AsyncMock()),
    ):
        from main import app
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post(
                "/hook",
                json={"sha": "not-a-valid-sha", "author": "user@test.com", "message": "test"},
            )
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_hook_queues_valid_commit():
    valid_sha = "a" * 40
    with (
        patch("main.monitor_repo", new=AsyncMock()),
        patch("main.process_commits", new=AsyncMock()),
        patch("main._broadcast", new=AsyncMock()),
        patch("main.retry_failed_reverts", new=AsyncMock()),
    ):
        from main import app, commit_queue
        # Drain existing queue
        while not commit_queue.empty():
            commit_queue.get_nowait()
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post(
                "/hook",
                json={"sha": valid_sha, "author": "user@test.com", "message": "test"},
            )
    assert resp.status_code == 200
    assert resp.json()["status"] == "queued"


@pytest.mark.asyncio
async def test_patch_config_with_invalid_path():
    with (
        patch("main.monitor_repo", new=AsyncMock()),
        patch("main.process_commits", new=AsyncMock()),
        patch("main._broadcast", new=AsyncMock()),
        patch("main.retry_failed_reverts", new=AsyncMock()),
    ):
        from main import app
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.patch(
                "/config",
                json={"watched_repo": "/nonexistent/path/to/nowhere"},
            )
    assert resp.status_code == 400
