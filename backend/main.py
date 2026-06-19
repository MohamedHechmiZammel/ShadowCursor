import asyncio
import json
import os
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from diff_analyzer import analyze_commit
from git_monitor import monitor_repo
from risk_scorer import CommitEvent, compute_and_act

load_dotenv()

WATCHED_REPO = os.getenv("WATCHED_REPO", ".")
RISK_THRESHOLD = float(os.getenv("RISK_THRESHOLD", "7.0"))

commit_queue: asyncio.Queue[tuple[str, str, str]] = asyncio.Queue()
sse_queue: asyncio.Queue[CommitEvent] = asyncio.Queue()
commit_history: list[dict] = []
config: dict = {"threshold": RISK_THRESHOLD, "watched_repo": WATCHED_REPO}


async def process_commits():
    while True:
        sha, author, message = await commit_queue.get()
        try:
            analysis = await asyncio.to_thread(analyze_commit, config["watched_repo"], sha)
            event = compute_and_act(
                repo_path=config["watched_repo"],
                sha=sha,
                author=author,
                message=message,
                analysis=analysis,
                threshold=config["threshold"],
            )
        except Exception as e:
            from datetime import datetime, timezone
            from risk_scorer import CommitEvent as CE
            event = CE(
                sha=sha, short_sha=sha[:8], message=message, author=author,
                timestamp=datetime.now(timezone.utc).isoformat(),
                ast_score=0, llm_score=0, final_score=0,
                patterns_found=[], reasoning=str(e), categories=["error"],
                status="error",
            )

        event_dict = event.to_dict()
        commit_history.insert(0, event_dict)
        if len(commit_history) > 200:
            commit_history.pop()
        await sse_queue.put(event)


@asynccontextmanager
async def lifespan(app: FastAPI):
    asyncio.create_task(monitor_repo(config["watched_repo"], commit_queue))
    asyncio.create_task(process_commits())
    yield


app = FastAPI(title="ShadowCursor", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/events")
async def sse_events(request: Request):
    # Each SSE consumer gets its own queue fed from the broadcast
    subscriber: asyncio.Queue[CommitEvent] = asyncio.Queue()
    subscribers.append(subscriber)

    async def generator():
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event = await asyncio.wait_for(subscriber.get(), timeout=15.0)
                    yield {"data": json.dumps(event.to_dict())}
                except asyncio.TimeoutError:
                    # Send a keepalive comment
                    yield {"comment": "keepalive"}
        finally:
            subscribers.remove(subscriber)

    return EventSourceResponse(generator())


subscribers: list[asyncio.Queue] = []


# Broadcast processed events to all SSE subscribers
async def _broadcast():
    while True:
        event = await sse_queue.get()
        for sub in list(subscribers):
            await sub.put(event)


@app.on_event("startup")
async def _start_broadcast():
    asyncio.create_task(_broadcast())


@app.get("/commits")
async def get_commits():
    return commit_history


@app.get("/config")
async def get_config():
    return config


class ConfigUpdate(BaseModel):
    threshold: float | None = None
    watched_repo: str | None = None


@app.patch("/config")
async def update_config(update: ConfigUpdate):
    if update.threshold is not None:
        config["threshold"] = update.threshold
    if update.watched_repo is not None:
        config["watched_repo"] = update.watched_repo
    return config


class HookPayload(BaseModel):
    sha: str
    author: str
    message: str


@app.post("/hook")
async def receive_hook(payload: HookPayload):
    """Accept direct push from git post-commit hook for immediate processing."""
    await commit_queue.put((payload.sha, payload.author, payload.message))
    return {"status": "queued"}
