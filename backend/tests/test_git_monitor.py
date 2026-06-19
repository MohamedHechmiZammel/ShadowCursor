import asyncio
from unittest.mock import MagicMock, patch

import pytest
import pytest_asyncio

from git_monitor import monitor_repo


def _make_subprocess_result(stdout: str) -> MagicMock:
    result = MagicMock()
    result.stdout = stdout
    result.returncode = 0
    return result


@pytest.mark.asyncio
async def test_new_commits_enqueued():
    sha = "a" * 40
    queue: asyncio.Queue = asyncio.Queue()

    seed_result = _make_subprocess_result("")  # No history on startup
    log_result = _make_subprocess_result(f"{sha} user@example.com initial commit\n")

    call_count = 0

    def fake_run(cmd, **kwargs):
        nonlocal call_count
        call_count += 1
        if "--format=%H" in cmd and "-50" in cmd:
            return seed_result
        return log_result

    with patch("git_monitor.subprocess.run", side_effect=fake_run):
        task = asyncio.create_task(monitor_repo(".", queue, base_interval=0.01))
        await asyncio.sleep(0.1)
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    assert not queue.empty()
    queued_sha, _, _ = queue.get_nowait()
    assert queued_sha == sha


@pytest.mark.asyncio
async def test_seen_commits_skipped():
    sha = "b" * 40
    queue: asyncio.Queue = asyncio.Queue()

    # Pre-seed the SHA in history so it's "seen"
    seed_result = _make_subprocess_result(f"{sha}\n")
    log_result = _make_subprocess_result(f"{sha} user@example.com old commit\n")

    def fake_run(cmd, **kwargs):
        if "--format=%H" in cmd and "-50" in cmd:
            return seed_result
        return log_result

    with patch("git_monitor.subprocess.run", side_effect=fake_run):
        task = asyncio.create_task(monitor_repo(".", queue, base_interval=0.01))
        await asyncio.sleep(0.1)
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    assert queue.empty()


@pytest.mark.asyncio
async def test_invalid_sha_skipped():
    queue: asyncio.Queue = asyncio.Queue()

    seed_result = _make_subprocess_result("")
    log_result = _make_subprocess_result("NOT_A_SHA user@example.com commit\n")

    def fake_run(cmd, **kwargs):
        if "--format=%H" in cmd and "-50" in cmd:
            return seed_result
        return log_result

    with patch("git_monitor.subprocess.run", side_effect=fake_run):
        task = asyncio.create_task(monitor_repo(".", queue, base_interval=0.01))
        await asyncio.sleep(0.1)
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    assert queue.empty()
