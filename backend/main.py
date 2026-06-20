import asyncio
import json
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from slowapi import Limiter
from slowapi.util import get_remote_address
from sse_starlette.sse import EventSourceResponse

from database import (
    init_db,
    load_commits,
    save_commit,
    sha_exists,
)
from diff_analyzer import analyze_commit
from git_monitor import monitor_repo
from revert_manager import retry_failed_reverts
from risk_scorer import CommitEvent, compute_and_act

load_dotenv()

WATCHED_REPO = os.getenv("WATCHED_REPO", ".")
RISK_THRESHOLD = float(os.getenv("RISK_THRESHOLD", "7.0"))
API_KEY = os.getenv("SHADOWCURSOR_API_KEY", "")
ALLOWED_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
STATIC_WEIGHT = float(os.getenv("STATIC_WEIGHT", "0.4"))
LLM_WEIGHT = float(os.getenv("LLM_WEIGHT", "0.6"))

_start_time = time.time()

commit_queue: asyncio.Queue[tuple[str, str, str]] = asyncio.Queue()
# maxsize=0 means unbounded for sse_queue (internal); subscriber queues are bounded
sse_queue: asyncio.Queue[dict] = asyncio.Queue()
subscribers: list[asyncio.Queue] = []
config: dict = {
    "threshold": RISK_THRESHOLD,
    "watched_repo": WATCHED_REPO,
    "static_weight": STATIC_WEIGHT,
    "llm_weight": LLM_WEIGHT,
}
db = None

limiter = Limiter(key_func=get_remote_address)


def get_repo_path() -> str:
    """Return the currently configured watched repo path."""
    return config["watched_repo"]


async def _broadcast() -> None:
    """Fan out each SSE event to all active subscriber queues, dropping events for slow consumers."""
    while True:
        event_dict = await sse_queue.get()
        for sub in list(subscribers):
            try:
                sub.put_nowait(event_dict)
            except asyncio.QueueFull:
                pass  # drop for slow consumers


async def process_commits() -> None:
    """Drain commit_queue and process each commit concurrently (max 3 in-flight via semaphore)."""
    semaphore = asyncio.Semaphore(3)

    async def process_one(sha: str, author: str, message: str) -> None:
        async with semaphore:
            try:
                if db is not None and await sha_exists(db, sha):
                    return
                analysis = await asyncio.to_thread(analyze_commit, config["watched_repo"], sha)
                event = await asyncio.to_thread(
                    compute_and_act,
                    config["watched_repo"],
                    sha,
                    author,
                    message,
                    analysis,
                    config["threshold"],
                    config["static_weight"],
                    config["llm_weight"],
                )
            except Exception as e:
                from datetime import datetime, timezone
                event = CommitEvent(
                    sha=sha,
                    short_sha=sha[:8],
                    message=message,
                    author=author,
                    timestamp=datetime.now(timezone.utc).isoformat(),
                    ast_score=0,
                    llm_score=0,
                    final_score=0,
                    patterns_found=[],
                    reasoning=str(e),
                    categories=["error"],
                    status="error",
                )

            event_dict = event.to_dict()
            if db is not None:
                await save_commit(db, event_dict)
            await sse_queue.put(event_dict)

    while True:
        sha, author, message = await commit_queue.get()
        asyncio.create_task(process_one(sha, author, message))


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Start background tasks on startup and cancel them on shutdown."""
    global db
    db = await init_db()
    tasks = [
        asyncio.create_task(monitor_repo(get_repo_path, commit_queue)),
        asyncio.create_task(process_commits()),
        asyncio.create_task(_broadcast()),
        asyncio.create_task(retry_failed_reverts(db, get_repo_path, sse_queue)),
    ]
    yield
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
    await db.close()


app = FastAPI(title="ShadowCursor", lifespan=lifespan)
app.state.limiter = limiter

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- Auth dependency ---

async def verify_api_key(x_api_key: str = Header(default="")) -> None:
    """Reject requests with a wrong or missing X-Api-Key header when SHADOWCURSOR_API_KEY is set."""
    if API_KEY and x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


# --- Path validation ---

def _validate_repo_path(path: str) -> str:
    """Resolve and validate that path exists and is a git repository."""
    p = Path(path).resolve()
    if not p.exists():
        raise HTTPException(status_code=400, detail=f"Path does not exist: {p}")
    if not (p / ".git").is_dir():
        raise HTTPException(status_code=400, detail=f"Not a git repository: {p}")
    return str(p)


# --- Endpoints ---

@app.get("/health")
async def health_check():
    """Return service health, uptime, queue depth, and subscriber count."""
    return {
        "status": "healthy",
        "uptime_seconds": round(time.time() - _start_time),
        "queue_depth": commit_queue.qsize(),
        "db_connected": db is not None,
        "subscriber_count": len(subscribers),
    }


@app.get("/events")
async def sse_events(request: Request):
    """Stream commit analysis events to the caller as Server-Sent Events."""
    subscriber: asyncio.Queue = asyncio.Queue(maxsize=50)
    subscribers.append(subscriber)

    async def generator():
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event_dict = await asyncio.wait_for(subscriber.get(), timeout=15.0)
                    yield {"data": json.dumps(event_dict)}
                except asyncio.TimeoutError:
                    yield {"comment": "keepalive"}
        finally:
            if subscriber in subscribers:
                subscribers.remove(subscriber)

    return EventSourceResponse(generator())


@app.get("/commits")
async def get_commits(
    limit: int = Query(default=50, le=200),
    offset: int = Query(default=0, ge=0),
    status: str | None = Query(default=None),
    author: str | None = Query(default=None),
    since: str | None = Query(default=None),
):
    """Return paginated commit history with optional filters for status, author, and timestamp."""
    if db is None:
        return []
    return await load_commits(db, limit=limit, offset=offset, status=status, author=author, since=since)


@app.get("/config")
async def get_config():
    """Return the current runtime configuration."""
    return config


class ConfigUpdate(BaseModel):
    threshold: float | None = None
    watched_repo: str | None = None
    static_weight: float | None = None
    llm_weight: float | None = None


@app.patch("/config", dependencies=[Depends(verify_api_key)])
async def update_config(update: ConfigUpdate):
    """Partially update runtime configuration; both weights must be supplied together and sum to 1.0."""
    if update.threshold is not None:
        config["threshold"] = float(update.threshold)
    if update.watched_repo is not None:
        config["watched_repo"] = _validate_repo_path(update.watched_repo)
    if update.static_weight is not None or update.llm_weight is not None:
        if update.static_weight is None or update.llm_weight is None:
            raise HTTPException(
                status_code=400,
                detail="Both static_weight and llm_weight must be provided together",
            )
        if abs(update.static_weight + update.llm_weight - 1.0) > 0.001:
            raise HTTPException(status_code=400, detail="static_weight + llm_weight must equal 1.0")
        config["static_weight"] = update.static_weight
        config["llm_weight"] = update.llm_weight
    return config


class HookPayload(BaseModel):
    sha: str
    author: str
    message: str


@app.post("/hook", dependencies=[Depends(verify_api_key)])
@limiter.limit("10/minute")
async def receive_hook(request: Request, payload: HookPayload):
    """Accept direct push from git post-commit hook for immediate processing."""
    import re
    if not re.match(r"^[0-9a-f]{40}$", payload.sha):
        raise HTTPException(status_code=400, detail="Invalid SHA format")
    await commit_queue.put((payload.sha, payload.author, payload.message))
    return {"status": "queued"}
