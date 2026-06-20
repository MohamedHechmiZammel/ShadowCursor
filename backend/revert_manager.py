import asyncio
import logging
import subprocess
from datetime import datetime, timezone
from typing import Callable

import aiosqlite

from database import get_failed_reverts, increment_retry, mark_abandoned, mark_reverted

logger = logging.getLogger(__name__)

RETRY_BACKOFF_SECONDS = [30, 120, 600]


async def retry_failed_reverts(
    db: aiosqlite.Connection,
    repo_path_getter: Callable[[], str],
    sse_queue: asyncio.Queue,
) -> None:
    """Background task that retries revert-failed commits with exponential backoff.

    Polls every 30 seconds. Backoff schedule: 30s → 120s → 600s.
    After 3 failed attempts, marks the commit as revert-abandoned and emits an SSE event.
    """
    while True:
        await asyncio.sleep(30)
        try:
            pending = await get_failed_reverts(db)
            for record in pending:
                retry_count = record["retry_count"]
                last_retry = record.get("last_retry_at")

                if last_retry:
                    elapsed = (
                        datetime.now(timezone.utc)
                        - datetime.fromisoformat(last_retry)
                    ).total_seconds()
                    required = RETRY_BACKOFF_SECONDS[min(retry_count, len(RETRY_BACKOFF_SECONDS) - 1)]
                    if elapsed < required:
                        continue

                repo_path = repo_path_getter()
                try:
                    subprocess.run(
                        ["git", "revert", "--no-edit", record["sha"]],
                        cwd=repo_path,
                        capture_output=True,
                        text=True,
                        check=True,
                        timeout=30,
                    )
                    await mark_reverted(db, record["sha"])
                    updated = dict(record)
                    updated["status"] = "reverted"
                    updated["revert_error"] = None
                    await sse_queue.put(updated)
                except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
                    if retry_count + 1 >= 3:
                        await mark_abandoned(db, record["sha"])
                        updated = dict(record)
                        updated["status"] = "revert-abandoned"
                        await sse_queue.put(updated)
                    else:
                        await increment_retry(db, record["sha"])
        except Exception:
            logger.exception("retry_failed_reverts encountered an unexpected error")
