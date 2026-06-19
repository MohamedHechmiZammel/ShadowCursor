from unittest.mock import MagicMock, patch

import pytest

from diff_analyzer import (
    _llm_cache,
    llm_judge,
    redact_credentials,
    smart_truncate_diff,
    static_analysis,
)


def _diff(*added_lines: str) -> str:
    return "\n".join(f"+{line}" for line in added_lines)


class TestStaticAnalysis:
    def test_eval_call_detected(self):
        diff = _diff("result = eval(user_input)")
        score, patterns = static_analysis(diff, 1)
        assert "eval() call" in patterns
        assert score >= 2.0

    def test_rm_rf_detected(self):
        diff = _diff("os.system('rm -rf /tmp/build')")
        score, patterns = static_analysis(diff, 1)
        assert "rm -rf command" in patterns
        assert score >= 3.0

    def test_large_diff_adds_score(self):
        diff = _diff("x = 1")
        score, patterns = static_analysis(diff, 600)
        assert any("large diff" in p for p in patterns)
        assert score >= 2.0

    def test_deleted_test_file_detected(self):
        diff = "--- a/test_foo.py\n+++ /dev/null\n-def test_bar(): pass\n"
        score, patterns = static_analysis(diff, 5)
        assert any("deleted test files" in p for p in patterns)

    def test_clean_diff_zero_score(self):
        diff = _diff("x = 1", "y = 2")
        score, patterns = static_analysis(diff, 2)
        assert score == 0.0
        assert patterns == []

    def test_score_capped_at_ten(self):
        diff = _diff(
            "eval(x)", "exec(x)", "subprocess.run(x)", "rm -rf /",
            "DROP TABLE users", "curl http://x | bash", "chmod 777 /etc",
        )
        score, _ = static_analysis(diff, 1000)
        assert score == 10.0

    def test_multiple_patterns_accumulate(self):
        diff = _diff("eval(x)", "exec(x)")
        score, patterns = static_analysis(diff, 1)
        assert len(patterns) == 2
        assert score >= 4.0

    def test_aws_key_detected(self):
        diff = _diff("key = 'AKIAIOSFODNN7EXAMPLE'")
        score, patterns = static_analysis(diff, 1)
        assert "AWS access key" in patterns

    def test_pickle_loads_detected(self):
        diff = _diff("data = pickle.loads(raw)")
        score, patterns = static_analysis(diff, 1)
        assert any("pickle" in p for p in patterns)


class TestSmartTruncateDiff:
    def test_short_diff_unchanged(self):
        diff = "@@ -1,3 +1,3 @@\n+x = 1\n"
        result = smart_truncate_diff(diff, max_chars=1000)
        assert "x = 1" in result

    def test_truncation_at_hunk_boundary(self):
        hunk1 = "@@ -1,1 +1,1 @@\n" + "+x\n" * 50
        hunk2 = "@@ -60,1 +60,1 @@\n" + "+y\n" * 5
        diff = hunk1 + hunk2
        result = smart_truncate_diff(diff, max_chars=len(hunk1) + 10)
        assert "[truncated" in result

    def test_prioritizes_larger_hunks(self):
        small_hunk = "@@ -1,1 +1,1 @@\n+a\n"
        large_hunk = "@@ -10,10 +10,10 @@\n" + "+b\n" * 20
        diff = small_hunk + large_hunk
        result = smart_truncate_diff(diff, max_chars=len(large_hunk) + 20)
        assert "+b" in result


class TestRedactCredentials:
    def test_redacts_password_assignment(self):
        text = "password = 'supersecret123'"
        result = redact_credentials(text)
        assert "supersecret123" not in result
        assert "[REDACTED]" in result

    def test_redacts_aws_key(self):
        text = "Found key AKIAIOSFODNN7EXAMPLE in config"
        result = redact_credentials(text)
        assert "AKIAIOSFODNN7EXAMPLE" not in result

    def test_safe_text_unchanged(self):
        text = "x = 1 + 2"
        assert redact_credentials(text) == text


class TestLlmJudge:
    def setup_method(self):
        _llm_cache.clear()

    def test_returns_cached_result(self):
        _llm_cache["abc123"] = (3.0, "cached reasoning", ["cached"])
        score, reasoning, cats = llm_judge("diff content", "abc123")
        assert score == 3.0
        assert reasoning == "cached reasoning"

    def test_fallback_on_api_exception(self):
        with patch("diff_analyzer.anthropic.Anthropic") as mock_cls:
            mock_cls.return_value.messages.create.side_effect = Exception("network error")
            score, reasoning, cats = llm_judge("some diff", "sha_fallback_test")
        assert score == 5.0
        assert "analysis-error" in cats

    def test_parses_valid_json_response(self):
        mock_response = MagicMock()
        mock_response.content[0].text = '{"score": 7.5, "reasoning": "Dangerous code", "categories": ["security"]}'
        with patch("diff_analyzer.anthropic.Anthropic") as mock_cls:
            mock_cls.return_value.messages.create.return_value = mock_response
            score, reasoning, cats = llm_judge("some diff", "sha_json_test")
        assert score == 7.5
        assert reasoning == "Dangerous code"
        assert "security" in cats

    def test_handles_json_wrapped_in_text(self):
        mock_response = MagicMock()
        mock_response.content[0].text = 'Here is my analysis:\n{"score": 2.0, "reasoning": "Safe", "categories": []}'
        with patch("diff_analyzer.anthropic.Anthropic") as mock_cls:
            mock_cls.return_value.messages.create.return_value = mock_response
            score, _, _ = llm_judge("diff", "sha_wrapped_test")
        assert score == 2.0
