# ShadowCursor

AI oversight layer for coding agents. Monitors git commits from any agent (Cursor, Claude Code, Copilot, etc.), scores each diff using static analysis + Claude Haiku, and auto-reverts changes that exceed a configurable risk threshold.

## Quick Start

### 1. Backend

```bash
cd backend
pip install -r requirements.txt
cp ../.env.example ../.env   # fill in ANTHROPIC_API_KEY and WATCHED_REPO
uvicorn main:app --reload
```

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 — make a commit in `WATCHED_REPO` and watch it appear.

## Configuration

| Env var | Default | Description |
|---|---|---|
| `ANTHROPIC_API_KEY` | required | Your Anthropic API key |
| `WATCHED_REPO` | `.` | Absolute path to the git repo to monitor |
| `RISK_THRESHOLD` | `7.0` | Score (0–10) above which commits are auto-reverted |

You can also change threshold live via the dashboard Settings panel or:

```bash
curl -X PATCH http://localhost:8000/config \
  -H "Content-Type: application/json" \
  -d '{"threshold": 5.0}'
```

## Risk Scoring

Final score = `0.4 × static_score + 0.6 × llm_score`

**Static patterns flagged:** eval/exec calls, shell injection, rm -rf, DROP TABLE, hardcoded credentials, large diffs (>500 lines), deleted test files.

**LLM judge:** Claude Haiku analyzes the full diff and returns a 0–10 score with reasoning and risk categories.

## Optional: Git Hook (instant, no polling)

```bash
python -c "from git_monitor import install_post_commit_hook; install_post_commit_hook('/path/to/repo')"
```

This installs a `post-commit` hook that pings the backend immediately on each commit.
