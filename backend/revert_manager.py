import asyncio
import subprocess
from datetime import datetime, timezone

import aiosqlite

from database import get_failed_reverts, increment_retry, mark_abandoned, mark_reverted

RETRY_BACKOFF_SECONDS = [30, 120, 600]


async def retry_failed_reverts(
    db: aiosqlite.Connection,
    repo_path_getter,
    sse_queue: asyncio.Queue,
) -> None:
    """Background task that retries revert-failed commits with exponential backoff."""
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
                        check=True,
                    )
                    await mark_reverted(db, record["sha"])
                    updated = dict(record)
                    updated["status"] = "reverted"
                    updated["revert_error"] = None
                    await sse_queue.put(updated)
                except subprocess.CalledProcessError:
                    if retry_count + 1 >= 3:
                        await mark_abandoned(db, record["sha"])
                        updated = dict(record)
                        updated["status"] = "revert-abandoned"
                        await sse_queue.put(updated)
                    else:
                        await increment_retry(db, record["sha"])
        except Exception:
            pass
