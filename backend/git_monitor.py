import asyncio
import subprocess
from pathlib import Path


async def monitor_repo(repo_path: str, commit_queue: asyncio.Queue, poll_interval: float = 3.0):
    seen: set[str] = set()
    path = Path(repo_path)

    # Seed seen set with existing commits so we don't re-analyze history on startup
    try:
        result = subprocess.run(
            ["git", "log", "--format=%H", "-50"],
            cwd=path,
            capture_output=True,
            text=True,
            check=True,
        )
        seen.update(result.stdout.strip().splitlines())
    except subprocess.CalledProcessError:
        pass

    while True:
        await asyncio.sleep(poll_interval)
        try:
            result = subprocess.run(
                ["git", "log", "--format=%H %ae %s", "-20"],
                cwd=path,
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
                if sha not in seen:
                    seen.add(sha)
                    new_commits.append((sha, author, message))

            for sha, author, message in new_commits:
                await commit_queue.put((sha, author, message))
        except subprocess.CalledProcessError:
            pass


def install_post_commit_hook(repo_path: str, backend_url: str = "http://localhost:8000"):
    """Install a git post-commit hook that hits the backend immediately on commit."""
    hook_path = Path(repo_path) / ".git" / "hooks" / "post-commit"
    hook_script = f"""#!/bin/sh
SHA=$(git rev-parse HEAD)
AUTHOR=$(git log -1 --format="%ae" HEAD)
MESSAGE=$(git log -1 --format="%s" HEAD)
curl -s -X POST "{backend_url}/hook" \\
  -H "Content-Type: application/json" \\
  -d "{{\"sha\": \"$SHA\", \"author\": \"$AUTHOR\", \"message\": \"$MESSAGE\"}}" &
"""
    hook_path.write_text(hook_script)
    hook_path.chmod(0o755)
