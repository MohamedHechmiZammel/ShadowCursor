import json
import os
from datetime import datetime, timezone

import aiosqlite

DB_PATH = os.getenv("DB_PATH", "/data/shadowcursor.db")


async def init_db() -> aiosqlite.Connection:
    """Open the SQLite database, create the commits table if absent, and return the connection."""
    db = await aiosqlite.connect(DB_PATH)
    db.row_factory = aiosqlite.Row
    await db.execute("""
        CREATE TABLE IF NOT EXISTS commits (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sha TEXT UNIQUE NOT NULL,
            short_sha TEXT NOT NULL,
            message TEXT NOT NULL,
            author TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            ast_score REAL NOT NULL,
            llm_score REAL NOT NULL,
            final_score REAL NOT NULL,
            patterns_found TEXT NOT NULL DEFAULT '[]',
            reasoning TEXT NOT NULL DEFAULT '',
            categories TEXT NOT NULL DEFAULT '[]',
            status TEXT NOT NULL,
            revert_error TEXT,
            retry_count INTEGER NOT NULL DEFAULT 0,
            last_retry_at TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
    """)
    await db.commit()
    return db


async def save_commit(db: aiosqlite.Connection, event_dict: dict) -> None:
    """Insert or update a commit record, preserving retry_count and last_retry_at on conflict."""
    await db.execute(
        """
        INSERT INTO commits
            (sha, short_sha, message, author, timestamp,
             ast_score, llm_score, final_score,
             patterns_found, reasoning, categories,
             status, revert_error)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(sha) DO UPDATE SET
            short_sha    = excluded.short_sha,
            message      = excluded.message,
            author       = excluded.author,
            timestamp    = excluded.timestamp,
            ast_score    = excluded.ast_score,
            llm_score    = excluded.llm_score,
            final_score  = excluded.final_score,
            patterns_found = excluded.patterns_found,
            reasoning    = excluded.reasoning,
            categories   = excluded.categories,
            status       = excluded.status,
            revert_error = excluded.revert_error
        """,
        (
            event_dict["sha"],
            event_dict["short_sha"],
            event_dict["message"],
            event_dict["author"],
            event_dict["timestamp"],
            event_dict["ast_score"],
            event_dict["llm_score"],
            event_dict["final_score"],
            json.dumps(event_dict["patterns_found"]),
            event_dict["reasoning"],
            json.dumps(event_dict["categories"]),
            event_dict["status"],
            event_dict.get("revert_error"),
        ),
    )
    await db.commit()


async def load_commits(
    db: aiosqlite.Connection,
    limit: int = 200,
    offset: int = 0,
    status: str | None = None,
    author: str | None = None,
    since: str | None = None,
) -> list[dict]:
    """Return commits ordered by creation time descending, with optional filters."""
    conditions = []
    params: list = []

    if status:
        conditions.append("status = ?")
        params.append(status)
    if author:
        conditions.append("author = ?")
        params.append(author)
    if since:
        conditions.append("timestamp >= ?")
        params.append(since)

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    params.extend([limit, offset])

    async with db.execute(
        f"SELECT * FROM commits {where} ORDER BY created_at DESC LIMIT ? OFFSET ?",
        params,
    ) as cursor:
        rows = await cursor.fetchall()

    return [_row_to_dict(row) for row in rows]


async def sha_exists(db: aiosqlite.Connection, sha: str) -> bool:
    """Return True if a commit with this SHA is already stored."""
    async with db.execute("SELECT 1 FROM commits WHERE sha = ?", (sha,)) as cursor:
        return await cursor.fetchone() is not None


async def get_failed_reverts(db: aiosqlite.Connection) -> list[dict]:
    """Return all revert-failed commits that have fewer than 3 retry attempts."""
    async with db.execute(
        "SELECT * FROM commits WHERE status = 'revert-failed' AND retry_count < 3"
    ) as cursor:
        rows = await cursor.fetchall()
    return [_row_to_dict(row) for row in rows]


async def increment_retry(db: aiosqlite.Connection, sha: str) -> None:
    """Increment retry_count and record the current UTC timestamp as last_retry_at."""
    now = datetime.now(timezone.utc).isoformat()
    await db.execute(
        "UPDATE commits SET retry_count = retry_count + 1, last_retry_at = ? WHERE sha = ?",
        (now, sha),
    )
    await db.commit()


async def mark_reverted(db: aiosqlite.Connection, sha: str) -> None:
    """Set status to 'reverted' and clear any stored revert error for this SHA."""
    await db.execute(
        "UPDATE commits SET status = 'reverted', revert_error = NULL WHERE sha = ?",
        (sha,),
    )
    await db.commit()


async def mark_abandoned(db: aiosqlite.Connection, sha: str) -> None:
    """Set status to 'revert-abandoned' after exhausting all retry attempts."""
    await db.execute(
        "UPDATE commits SET status = 'revert-abandoned' WHERE sha = ?",
        (sha,),
    )
    await db.commit()


def _row_to_dict(row: aiosqlite.Row) -> dict:
    """Convert an aiosqlite Row to a plain dict, deserializing JSON list fields."""
    d = dict(row)
    d["patterns_found"] = json.loads(d["patterns_found"])
    d["categories"] = json.loads(d["categories"])
    return d
