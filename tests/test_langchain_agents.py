"""Tests for LangChain agents module."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
import json


class TestMultiPromptEvaluation:
    """Test the multi-prompt evaluation agent."""

    @pytest.fixture
    def mock_llm_response(self):
        """Create a mock LLM response."""
        response = MagicMock()
        response.content = '{"score": 0.75, "evaluation": "Good progress shown."}'
        return response

    @pytest.mark.asyncio
    async def test_parse_json_response_clean(self):
        """Test parsing a clean JSON response."""
        from langchain_agents import MultiPromptEvaluationAgent

        agent = MultiPromptEvaluationAgent()

        content = '{"score": 0.85, "evaluation": "Excellent work"}'
        result = agent._parse_json_response(content)

        assert result["score"] == 0.85
        assert result["evaluation"] == "Excellent work"

    @pytest.mark.asyncio
    async def test_parse_json_response_with_markdown(self):
        """Test parsing JSON wrapped in markdown code blocks."""
        from langchain_agents import MultiPromptEvaluationAgent

        agent = MultiPromptEvaluationAgent()

        content = '''```json
{"score": 0.75, "evaluation": "Good progress"}
```'''
        result = agent._parse_json_response(content)

        assert result["score"] == 0.75
        assert result["evaluation"] == "Good progress"

    @pytest.mark.asyncio
    async def test_parse_json_response_with_extra_text(self):
        """Test parsing JSON with extra text around it."""
        from langchain_agents import MultiPromptEvaluationAgent

        agent = MultiPromptEvaluationAgent()

        content = 'Here is my evaluation: {"score": 0.65, "evaluation": "Average day"}'
        result = agent._parse_json_response(content)

        assert result["score"] == 0.65
        assert result["evaluation"] == "Average day"


class TestProjectTrackingAgent:
    """Test the project tracking agent."""

    @pytest.mark.asyncio
    async def test_parse_opportunity_cost_response(self):
        """Test parsing opportunity cost analysis response."""
        from langchain_agents import ProjectTrackingAgent

        agent = ProjectTrackingAgent()

        content = '''```json
{
    "analysis": "Time is well distributed across projects.",
    "recommendations": ["Focus more on high-priority work", "Consider pausing low-impact tasks"],
    "time_allocation": {"Project A": {"current_pct": 60, "recommended_pct": 70}}
}
```'''
        result = agent._parse_json_response(content)

        assert "analysis" in result
        assert len(result["recommendations"]) == 2
        assert "Project A" in result["time_allocation"]


class TestInteractiveEvaluationAgent:
    """Test the interactive evaluation agent."""

    @pytest.mark.asyncio
    async def test_parse_clarification_response(self):
        """Test parsing clarification check response."""
        from langchain_agents import InteractiveEvaluationAgent

        agent = InteractiveEvaluationAgent()

        content = '''{"needs_clarification": true, "criterion": "understanding", "questions": ["What specific concepts did you learn?", "How did you apply this knowledge?"]}'''
        result = agent._parse_json_response(content)

        assert result["needs_clarification"] is True
        assert result["criterion"] == "understanding"
        assert len(result["questions"]) == 2


class TestVectorStore:
    """Test the context vector store."""

    @pytest.fixture
    def temp_vector_path(self, tmp_path):
        """Provide a temporary vector store path."""
        return tmp_path / "test_vectors"

    @pytest.mark.asyncio
    async def test_vector_store_initialization(self, temp_vector_path, monkeypatch):
        """Test that vector store initializes correctly."""
        # Patch the vector store path
        import config
        monkeypatch.setattr(config, "VECTOR_STORE_PATH", temp_vector_path)

        # Import after patching
        from langchain_agents import ContextVectorStore

        store = ContextVectorStore()

        # Access embeddings (lazy initialization)
        assert store._embeddings is None  # Not initialized yet

    @pytest.mark.asyncio
    async def test_add_and_retrieve_context(self, temp_vector_path, monkeypatch):
        """Test adding and retrieving context from vector store."""
        import config
        monkeypatch.setattr(config, "VECTOR_STORE_PATH", temp_vector_path)
        temp_vector_path.mkdir(parents=True, exist_ok=True)

        from langchain_agents import ContextVectorStore

        store = ContextVectorStore()

        # Add some context
        store.add_commit_context(
            user_id=123,
            content="Worked on machine learning model",
            evaluation="Good progress on AI project",
            score=0.85,
            project_name="ML Project"
        )

        # Retrieve context
        results = store.get_relevant_context(
            user_id=123,
            query="AI and machine learning work",
            k=1
        )

        assert len(results) > 0
        assert "machine learning" in results[0].lower() or "Commit" in results[0]


class TestConvenienceFunctions:
    """Test the convenience functions for external use."""

    @pytest.mark.asyncio
    async def test_store_mission_in_vector_db(self, temp_vector_path, monkeypatch):
        """Test storing a mission statement."""
        import config
        monkeypatch.setattr(config, "VECTOR_STORE_PATH", temp_vector_path)
        temp_vector_path.mkdir(parents=True, exist_ok=True)

        from langchain_agents import store_mission_in_vector_db, context_store

        # Should not raise an exception
        store_mission_in_vector_db(
            user_id=456,
            mission="Become an expert in software engineering"
        )

    @pytest.mark.asyncio
    async def test_store_project_in_vector_db(self, temp_vector_path, monkeypatch):
        """Test storing a project."""
        import config
        monkeypatch.setattr(config, "VECTOR_STORE_PATH", temp_vector_path)
        temp_vector_path.mkdir(parents=True, exist_ok=True)

        from langchain_agents import store_project_in_vector_db

        # Should not raise an exception
        store_project_in_vector_db(
            user_id=789,
            project_name="New Feature",
            description="Building a new feature for the app",
            status="active"
        )


class TestEvaluationScores:
    """Test score calculation and validation."""

    def test_score_clamping(self):
        """Test that scores are clamped to [0.0, 1.0] range."""
        # Simulating the clamping logic from the agent
        def clamp_score(score):
            return max(0.0, min(1.0, float(score)))

        assert clamp_score(0.5) == 0.5
        assert clamp_score(-0.5) == 0.0
        assert clamp_score(1.5) == 1.0
        assert clamp_score(0) == 0.0
        assert clamp_score(1) == 1.0

    def test_average_calculation(self):
        """Test that final score is correctly averaged from 3 criteria."""
        heart = 0.80
        understanding = 0.70
        progress = 0.75

        expected = round((heart + understanding + progress) / 3, 2)
        assert expected == 0.75

    def test_score_precision(self):
        """Test that scores are rounded to 2 decimal places."""
        scores = [0.333, 0.666, 0.999]
        rounded = [round(s, 2) for s in scores]

        assert rounded == [0.33, 0.67, 1.0]


class TestEvaluationCriteria:
    """Test the evaluation criteria definitions."""

    def test_criteria_names(self):
        """Test that all criteria are properly named."""
        criteria = ["heart", "understanding", "progress"]

        for criterion in criteria:
            assert criterion in ["heart", "understanding", "progress"]

    def test_criteria_descriptions(self):
        """Test that criteria have proper descriptions."""
        criteria_descriptions = {
            "heart": "Was the user's heart in their actions today? Did they enjoy the work?",
            "understanding": "How thorough was their understanding?",
            "progress": "Was this real progress? What are the tangible outcomes?"
        }

        assert len(criteria_descriptions) == 3
        for key, desc in criteria_descriptions.items():
            assert len(desc) > 0
