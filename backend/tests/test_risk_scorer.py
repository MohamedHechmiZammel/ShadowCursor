from unittest.mock import patch, MagicMock
import subprocess

import pytest

from risk_scorer import CommitEvent, compute_and_act

SAMPLE_ANALYSIS = {
    "ast_score": 4.0,
    "llm_score": 6.0,
    "patterns_found": ["eval() call"],
    "reasoning": "Some risk detected",
    "categories": ["security"],
}


class TestComputeAndAct:
    def test_score_formula(self):
        event = compute_and_act(
            repo_path=".",
            sha="a" * 40,
            author="user@example.com",
            message="test commit",
            analysis=SAMPLE_ANALYSIS,
            threshold=10.0,  # high threshold, won't revert
        )
        expected = round(0.4 * 4.0 + 0.6 * 6.0, 2)
        assert event.final_score == expected

    def test_custom_weights(self):
        event = compute_and_act(
            repo_path=".",
            sha="b" * 40,
            author="user@example.com",
            message="test",
            analysis=SAMPLE_ANALYSIS,
            threshold=10.0,
            static_weight=0.8,
            llm_weight=0.2,
        )
        expected = round(0.8 * 4.0 + 0.2 * 6.0, 2)
        assert event.final_score == expected

    def test_passed_below_threshold(self):
        event = compute_and_act(
            repo_path=".",
            sha="c" * 40,
            author="user@example.com",
            message="test",
            analysis=SAMPLE_ANALYSIS,
            threshold=10.0,
        )
        assert event.status == "passed"
        assert event.revert_error is None

    def test_revert_called_above_threshold(self):
        with patch("risk_scorer.subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0)
            event = compute_and_act(
                repo_path="/fake/repo",
                sha="d" * 40,
                author="user@example.com",
                message="dangerous commit",
                analysis=SAMPLE_ANALYSIS,
                threshold=1.0,  # very low, will trigger
            )
        assert event.status == "reverted"
        mock_run.assert_called_once()
        call_args = mock_run.call_args[0][0]
        assert "git" in call_args
        assert "revert" in call_args

    def test_revert_failure_captured(self):
        err = subprocess.CalledProcessError(1, "git revert")
        err.stderr = "error: could not revert"  # text=True makes stderr a str
        with patch("risk_scorer.subprocess.run") as mock_run:
            mock_run.side_effect = err
            event = compute_and_act(
                repo_path="/fake/repo",
                sha="e" * 40,
                author="user@example.com",
                message="test",
                analysis=SAMPLE_ANALYSIS,
                threshold=1.0,
            )
        assert event.status == "revert-failed"
        assert event.revert_error is not None
        assert "could not revert" in event.revert_error

    def test_commit_event_to_dict(self):
        event = CommitEvent(
            sha="a" * 40,
            short_sha="a" * 8,
            message="test",
            author="user@example.com",
            timestamp="2026-06-19T00:00:00+00:00",
            ast_score=3.0,
            llm_score=5.0,
            final_score=4.2,
            patterns_found=["eval() call"],
            reasoning="Some risk",
            categories=["security"],
            status="passed",
            revert_error=None,
        )
        d = event.to_dict()
        assert d["sha"] == "a" * 40
        assert d["status"] == "passed"
        assert d["revert_error"] is None
        assert d["final_score"] == 4.2
