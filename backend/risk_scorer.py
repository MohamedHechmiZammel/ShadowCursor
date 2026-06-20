import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class CommitEvent:
    sha: str
    short_sha: str
    message: str
    author: str
    timestamp: str
    ast_score: float
    llm_score: float
    final_score: float
    patterns_found: list[str]
    reasoning: str
    categories: list[str]
    status: str  # "passed" | "reverted" | "revert-failed" | "revert-abandoned" | "error"
    revert_error: str | None = None

    def to_dict(self) -> dict:
        """Serialize the event to a JSON-safe dict for SSE streaming and database storage."""
        return {
            "sha": self.sha,
            "short_sha": self.short_sha,
            "message": self.message,
            "author": self.author,
            "timestamp": self.timestamp,
            "ast_score": self.ast_score,
            "llm_score": self.llm_score,
            "final_score": self.final_score,
            "patterns_found": self.patterns_found,
            "reasoning": self.reasoning,
            "categories": self.categories,
            "status": self.status,
            "revert_error": self.revert_error,
        }


def compute_and_act(
    repo_path: str,
    sha: str,
    author: str,
    message: str,
    analysis: dict,
    threshold: float,
    static_weight: float = 0.4,
    llm_weight: float = 0.6,
) -> CommitEvent:
    """Combine static and LLM scores, auto-revert if above threshold, and return a CommitEvent."""
    ast_score = analysis["ast_score"]
    llm_score = analysis["llm_score"]

    final_score = round(static_weight * ast_score + llm_weight * llm_score, 2)

    status = "passed"
    revert_error = None

    if final_score >= threshold:
        try:
            subprocess.run(
                ["git", "revert", "--no-edit", sha],
                cwd=repo_path,
                capture_output=True,
                text=True,
                check=True,
                timeout=30,
            )
            status = "reverted"
        except subprocess.TimeoutExpired:
            status = "revert-failed"
            revert_error = "git revert timed out after 30s"
        except subprocess.CalledProcessError as e:
            status = "revert-failed"
            revert_error = (e.stderr or "")[:200].strip()

    return CommitEvent(
        sha=sha,
        short_sha=sha[:8],
        message=message,
        author=author,
        timestamp=datetime.now(timezone.utc).isoformat(),
        ast_score=ast_score,
        llm_score=llm_score,
        final_score=final_score,
        patterns_found=analysis["patterns_found"],
        reasoning=analysis["reasoning"],
        categories=analysis["categories"],
        status=status,
        revert_error=revert_error,
    )
