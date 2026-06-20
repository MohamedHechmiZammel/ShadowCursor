import asyncio
from unittest.mock import MagicMock, patch

import pytest

from git_monitor import monitor_repo


def _make_subprocess_result(stdout: str) -> MagicMock:
    result = MagicMock()
    result.stdout = stdout
    result.returncode = 0
    return result


def _getter(path: str):
    return lambda: path


@pytest.mark.asyncio
async def test_new_commits_enqueued():
    sha = "a" * 40
    queue: asyncio.Queue = asyncio.Queue()

    seed_result = _make_subprocess_result("")  # No history on startup
    log_result = _make_subprocess_result(f"{sha} user@example.com initial commit\n")

    def fake_run(cmd, **kwargs):
        if "--format=%H" in cmd and "-50" in cmd:
            return seed_result
        return log_result

    with patch("git_monitor.subprocess.run", side_effect=fake_run):
        task = asyncio.create_task(monitor_repo(_getter("."), queue, base_interval=0.01))
        await asyncio.sleep(0.15)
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

    seed_result = _make_subprocess_result(f"{sha}\n")
    log_result = _make_subprocess_result(f"{sha} user@example.com old commit\n")

    def fake_run(cmd, **kwargs):
        if "--format=%H" in cmd and "-50" in cmd:
            return seed_result
        return log_result

    with patch("git_monitor.subprocess.run", side_effect=fake_run):
        task = asyncio.create_task(monitor_repo(_getter("."), queue, base_interval=0.01))
        await asyncio.sleep(0.15)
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
        task = asyncio.create_task(monitor_repo(_getter("."), queue, base_interval=0.01))
        await asyncio.sleep(0.15)
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    assert queue.empty()


@pytest.mark.asyncio
async def test_repo_change_reseeds():
    """When the getter returns a new path, the poller resets its seen set."""
    sha_old = "c" * 40
    sha_new = "d" * 40
    queue: asyncio.Queue = asyncio.Queue()

    calls = {"count": 0}
    repo = {"path": "/old"}

    seed_result_old = _make_subprocess_result(f"{sha_old}\n")
    seed_result_new = _make_subprocess_result("")
    log_result = _make_subprocess_result(f"{sha_new} user@example.com new commit\n")

    def fake_run(cmd, **kwargs):
        cwd = str(kwargs.get("cwd", ""))
        if "--format=%H" in cmd and "-50" in cmd:
            return seed_result_old if "/old" in cwd else seed_result_new
        return log_result

    def path_getter():
        return repo["path"]

    with patch("git_monitor.subprocess.run", side_effect=fake_run):
        task = asyncio.create_task(monitor_repo(path_getter, queue, base_interval=0.01))
        await asyncio.sleep(0.05)
        repo["path"] = "/new"  # Simulate repo change via config update
        await asyncio.sleep(0.15)
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    assert not queue.empty()
    queued_sha, _, _ = queue.get_nowait()
    assert queued_sha == sha_new
