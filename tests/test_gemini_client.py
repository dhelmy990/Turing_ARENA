"""Tests for Gemini LLM client."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
import json


class TestBuildEvaluationPrompt:
    """Tests for prompt building."""

    def test_build_prompt_with_mission(self):
        """Test prompt includes mission statement."""
        from gemini_client import build_evaluation_prompt

        prompt = build_evaluation_prompt(
            mission="Become a senior engineer",
            recent_commits=[],
            today_commit="Worked on code review"
        )

        assert "Become a senior engineer" in prompt
        assert "Worked on code review" in prompt

    def test_build_prompt_without_mission(self):
        """Test prompt handles missing mission."""
        from gemini_client import build_evaluation_prompt

        prompt = build_evaluation_prompt(
            mission=None,
            recent_commits=[],
            today_commit="Did some work"
        )

        assert "No mission statement set yet" in prompt

    def test_build_prompt_with_history(self):
        """Test prompt includes commit history."""
        from gemini_client import build_evaluation_prompt

        recent = [
            {"committed_at": "2024-01-15 10:00:00", "score": 0.7, "content": "Day 1"},
            {"committed_at": "2024-01-16 10:00:00", "score": 0.8, "content": "Day 2"},
        ]

        prompt = build_evaluation_prompt(
            mission="Test mission",
            recent_commits=recent,
            today_commit="Today's work"
        )

        assert "0.7" in prompt
        assert "0.8" in prompt
        assert "Day 1" in prompt

    def test_build_prompt_truncates_long_content(self):
        """Test prompt truncates long commit content."""
        from gemini_client import build_evaluation_prompt

        long_content = "A" * 200

        recent = [
            {"committed_at": "2024-01-15", "score": 0.5, "content": long_content}
        ]

        prompt = build_evaluation_prompt(
            mission="Test",
            recent_commits=recent,
            today_commit="Today"
        )

        # Should truncate to 100 chars
        assert "A" * 100 in prompt
        assert "A" * 150 not in prompt


class TestEvaluateCommit:
    """Tests for commit evaluation."""

    @pytest.mark.asyncio
    async def test_evaluate_commit_success(self):
        """Test successful evaluation."""
        from gemini_client import evaluate_commit

        mock_response = MagicMock()
        mock_response.text = '{"score": 0.75, "evaluation": "Good work!"}'

        with patch("gemini_client.model") as mock_model:
            mock_model.generate_content_async = AsyncMock(return_value=mock_response)

            result = await evaluate_commit(
                mission="Be productive",
                recent_commits=[],
                today_commit="Completed feature X"
            )

        assert result["score"] == 0.75
        assert result["evaluation"] == "Good work!"

    @pytest.mark.asyncio
    async def test_evaluate_commit_with_markdown_code_block(self):
        """Test parsing JSON from markdown code block."""
        from gemini_client import evaluate_commit

        mock_response = MagicMock()
        mock_response.text = '```json\n{"score": 0.8, "evaluation": "Great!"}\n```'

        with patch("gemini_client.model") as mock_model:
            mock_model.generate_content_async = AsyncMock(return_value=mock_response)

            result = await evaluate_commit(
                mission="Test",
                recent_commits=[],
                today_commit="Test commit"
            )

        assert result["score"] == 0.8

    @pytest.mark.asyncio
    async def test_evaluate_commit_clamps_score(self):
        """Test score is clamped between 0 and 1."""
        from gemini_client import evaluate_commit

        # Test score > 1
        mock_response = MagicMock()
        mock_response.text = '{"score": 1.5, "evaluation": "Amazing!"}'

        with patch("gemini_client.model") as mock_model:
            mock_model.generate_content_async = AsyncMock(return_value=mock_response)

            result = await evaluate_commit(
                mission="Test",
                recent_commits=[],
                today_commit="Test"
            )

        assert result["score"] == 1.0

    @pytest.mark.asyncio
    async def test_evaluate_commit_clamps_negative_score(self):
        """Test negative score is clamped to 0."""
        from gemini_client import evaluate_commit

        mock_response = MagicMock()
        mock_response.text = '{"score": -0.5, "evaluation": "Bad day"}'

        with patch("gemini_client.model") as mock_model:
            mock_model.generate_content_async = AsyncMock(return_value=mock_response)

            result = await evaluate_commit(
                mission="Test",
                recent_commits=[],
                today_commit="Test"
            )

        assert result["score"] == 0.0

    @pytest.mark.asyncio
    async def test_evaluate_commit_handles_json_error(self):
        """Test handling of invalid JSON response."""
        from gemini_client import evaluate_commit

        mock_response = MagicMock()
        mock_response.text = "This is not valid JSON at all"

        with patch("gemini_client.model") as mock_model:
            mock_model.generate_content_async = AsyncMock(return_value=mock_response)

            result = await evaluate_commit(
                mission="Test",
                recent_commits=[],
                today_commit="Test"
            )

        # Should return default score
        assert result["score"] == 0.5
        assert "parsing" in result["evaluation"].lower() or "default" in result["evaluation"].lower()

    @pytest.mark.asyncio
    async def test_evaluate_commit_extracts_numeric_score(self):
        """Test extracting score from non-JSON response."""
        from gemini_client import evaluate_commit

        mock_response = MagicMock()
        mock_response.text = "I would give this a 0.7 out of 1.0"

        with patch("gemini_client.model") as mock_model:
            mock_model.generate_content_async = AsyncMock(return_value=mock_response)

            result = await evaluate_commit(
                mission="Test",
                recent_commits=[],
                today_commit="Test"
            )

        assert result["score"] == 0.7

    @pytest.mark.asyncio
    async def test_evaluate_commit_handles_api_error(self):
        """Test handling of API errors."""
        from gemini_client import evaluate_commit

        with patch("gemini_client.model") as mock_model:
            mock_model.generate_content_async = AsyncMock(
                side_effect=Exception("API Error")
            )

            result = await evaluate_commit(
                mission="Test",
                recent_commits=[],
                today_commit="Test"
            )

        assert result["score"] == 0.5
        assert "error" in result["evaluation"].lower()

    @pytest.mark.asyncio
    async def test_evaluate_commit_rounds_score(self):
        """Test score is rounded to 2 decimal places."""
        from gemini_client import evaluate_commit

        mock_response = MagicMock()
        mock_response.text = '{"score": 0.756789, "evaluation": "Good"}'

        with patch("gemini_client.model") as mock_model:
            mock_model.generate_content_async = AsyncMock(return_value=mock_response)

            result = await evaluate_commit(
                mission="Test",
                recent_commits=[],
                today_commit="Test"
            )

        assert result["score"] == 0.76
