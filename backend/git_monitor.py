import asyncio
import re
import subprocess
from pathlib import Path
from typing import Callable

_SHA_RE = re.compile(r"^[0-9a-f]{40}$")


async def monitor_repo(
    repo_path_getter: Callable[[], str],
    commit_queue: asyncio.Queue,
    base_interval: float = 3.0,
) -> None:
    """Poll the git repo for new commits and enqueue (sha, author, message) tuples.

    Detects repo path changes via repo_path_getter and resets the seen-set on change.
    Uses adaptive backoff: interval grows up to 60s when no new commits are found,
    and resets to base_interval immediately when new commits appear.
    """
    seen: set[str] = set()
    current_path: Path | None = None

    interval = base_interval
    consecutive_empty = 0

    while True:
        new_path = Path(repo_path_getter())

        if new_path != current_path:
            # Repo changed (or first run) — reset seen set and re-seed from new repo
            current_path = new_path
            seen = set()
            consecutive_empty = 0
            interval = base_interval
            try:
                result = subprocess.run(
                    ["git", "log", "--format=%H", "-50"],
                    cwd=current_path,
                    capture_output=True,
                    text=True,
                    check=True,
                )
                seen.update(result.stdout.strip().splitlines())
            except subprocess.CalledProcessError:
                pass

        await asyncio.sleep(interval)

        try:
            result = subprocess.run(
                ["git", "log", "--format=%H %ae %s", "-20"],
                cwd=current_path,
                capture_output=True,
                text=True,
                check=True,
            )
            lines = result.stdout.strip().splitlines()
            new_commits = []
            for line in reversed(lines):
                parts = line.split(" ", 2)
                if len(parts) < 3:
                    continue
                sha, author, message = parts[0], parts[1], parts[2]
                if not _SHA_RE.match(sha):
                    continue
                if sha not in seen:
                    seen.add(sha)
                    new_commits.append((sha, author, message))

            if new_commits:
                consecutive_empty = 0
                interval = base_interval
                for sha, author, message in new_commits:
                    await commit_queue.put((sha, author, message))
            else:
                consecutive_empty += 1
                interval = min(base_interval * (1.2 ** consecutive_empty), 60.0)

        except subprocess.CalledProcessError:
            pass


def install_post_commit_hook(
    repo_path: str,
    backend_url: str = "http://localhost:8000",
    api_key: str = "",
) -> None:
    """Install a git post-commit hook that hits the backend immediately on commit."""
    hook_path = Path(repo_path) / ".git" / "hooks" / "post-commit"
    auth_header = f'-H "X-Api-Key: {api_key}"' if api_key else ""
    hook_script = f"""#!/bin/sh
SHA=$(git rev-parse HEAD)
AUTHOR=$(git log -1 --format="%ae" HEAD)
MESSAGE=$(git log -1 --format="%s" HEAD)
curl -s -X POST "{backend_url}/hook" \\
  -H "Content-Type: application/json" \\
  {auth_header} \\
  -d "{{\"sha\": \"$SHA\", \"author\": \"$AUTHOR\", \"message\": \"$MESSAGE\"}}" &
"""
    hook_path.write_text(hook_script)
    hook_path.chmod(0o755)
