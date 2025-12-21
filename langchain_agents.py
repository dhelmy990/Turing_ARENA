"""
LangChain Agents for Accountability Bot

This module provides:
1. Multi-prompt evaluation agent with 3-criteria rubric
2. Project tracking agent with opportunity cost estimation
3. HuggingFace vector database for context retrieval
"""

import json
import asyncio
from typing import Optional, TypedDict, Annotated, Sequence
from operator import add
from datetime import datetime

from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, SystemMessage
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.output_parsers import JsonOutputParser
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_community.vectorstores import Chroma
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langgraph.graph import StateGraph, END

from config import GEMINI_API_KEY, VECTOR_STORE_PATH, HUGGINGFACE_API_KEY
import os

# Set to True to disable vector store (faster startup, no model download)
DISABLE_VECTOR_STORE = os.getenv("DISABLE_VECTOR_STORE", "false").lower() == "true"


# ============================================
# LLM Configuration
# ============================================

def get_llm(temperature: float = 0.1):
    """Get a configured Gemini LLM instance."""
    return ChatGoogleGenerativeAI(
        model="gemini-2.5-flash",
        google_api_key=GEMINI_API_KEY,
        temperature=temperature,
        convert_system_message_to_human=True,
    )


# ============================================
# HuggingFace Vector Store for Context Retrieval
# ============================================

class ContextVectorStore:
    """Vector store for storing and retrieving user context using HuggingFace embeddings."""

    def __init__(self):
        self._embeddings = None
        self._vectorstore = None

    @property
    def embeddings(self):
        if self._embeddings is None:
            self._embeddings = HuggingFaceEmbeddings(
                model_name="sentence-transformers/all-MiniLM-L6-v2",
                model_kwargs={'device': 'cpu'},
                encode_kwargs={'normalize_embeddings': True}
            )
        return self._embeddings

    @property
    def vectorstore(self):
        if self._vectorstore is None:
            VECTOR_STORE_PATH.mkdir(parents=True, exist_ok=True)
            self._vectorstore = Chroma(
                persist_directory=str(VECTOR_STORE_PATH),
                embedding_function=self.embeddings,
                collection_name="accountability_context"
            )
        return self._vectorstore

    def add_commit_context(
        self,
        user_id: int,
        content: str,
        evaluation: str,
        score: float,
        project_name: Optional[str] = None
    ):
        """Add a commit to the vector store for context retrieval."""
        metadata = {
            "user_id": user_id,
            "type": "commit",
            "score": score,
            "timestamp": datetime.utcnow().isoformat(),
        }
        if project_name:
            metadata["project"] = project_name

        text = f"Commit: {content}\nEvaluation: {evaluation}"
        self.vectorstore.add_texts([text], metadatas=[metadata])

    def add_mission_context(self, user_id: int, mission: str):
        """Add a mission statement to the vector store."""
        metadata = {
            "user_id": user_id,
            "type": "mission",
            "timestamp": datetime.utcnow().isoformat(),
        }
        self.vectorstore.add_texts([f"Mission: {mission}"], metadatas=[metadata])

    def add_project_context(
        self,
        user_id: int,
        project_name: str,
        description: str,
        status: str
    ):
        """Add a project to the vector store."""
        metadata = {
            "user_id": user_id,
            "type": "project",
            "project_name": project_name,
            "status": status,
            "timestamp": datetime.utcnow().isoformat(),
        }
        text = f"Project: {project_name}\nDescription: {description}\nStatus: {status}"
        self.vectorstore.add_texts([text], metadatas=[metadata])

    def get_relevant_context(
        self,
        user_id: int,
        query: str,
        k: int = 5,
        context_type: Optional[str] = None
    ) -> list[str]:
        """Retrieve relevant context for a user's query."""
        filter_dict = {"user_id": user_id}
        if context_type:
            filter_dict["type"] = context_type

        try:
            results = self.vectorstore.similarity_search(
                query,
                k=k,
                filter=filter_dict
            )
            return [doc.page_content for doc in results]
        except Exception:
            return []


# Global vector store instance
context_store = ContextVectorStore()


# ============================================
# Multi-Prompt Evaluation Agent
# ============================================

class EvaluationState(TypedDict):
    """State for the multi-prompt evaluation agent."""
    mission: str
    commit_content: str
    recent_commits: list[dict]
    relevant_context: list[str]
    messages: Annotated[Sequence[BaseMessage], add]
    heart_score: Optional[float]
    heart_evaluation: Optional[str]
    understanding_score: Optional[float]
    understanding_evaluation: Optional[str]
    progress_score: Optional[float]
    progress_evaluation: Optional[str]
    final_score: Optional[float]
    final_evaluation: Optional[str]
    current_stage: str
    follow_up_question: Optional[str]
    user_response: Optional[str]


class MultiPromptEvaluationAgent:
    """
    Agent that evaluates commits through multi-turn conversation.

    Evaluates on 3 criteria:
    1. Heart: Was the user's heart in their actions? Did they enjoy the work?
    2. Understanding: How thorough was their understanding?
    3. Progress: Was this real progress with tangible outcomes?
    """

    def __init__(self):
        self.llm = get_llm(temperature=0.2)
        self.graph = self._build_graph()

    def _build_graph(self) -> StateGraph:
        """Build the evaluation workflow graph."""
        workflow = StateGraph(EvaluationState)

        # Add nodes
        workflow.add_node("initialize", self._initialize_node)
        workflow.add_node("evaluate_heart", self._evaluate_heart_node)
        workflow.add_node("evaluate_understanding", self._evaluate_understanding_node)
        workflow.add_node("evaluate_progress", self._evaluate_progress_node)
        workflow.add_node("calculate_final", self._calculate_final_node)

        # Add edges
        workflow.set_entry_point("initialize")
        workflow.add_edge("initialize", "evaluate_heart")
        workflow.add_edge("evaluate_heart", "evaluate_understanding")
        workflow.add_edge("evaluate_understanding", "evaluate_progress")
        workflow.add_edge("evaluate_progress", "calculate_final")
        workflow.add_edge("calculate_final", END)

        return workflow.compile()

    async def _initialize_node(self, state: EvaluationState) -> dict:
        """Initialize the evaluation with context."""
        # Format recent commits for context
        history = []
        for commit in state.get("recent_commits", [])[:5]:
            score = commit.get("score", "N/A")
            content = commit.get("content", "")[:100]
            history.append(f"- Score {score}: {content}")

        history_text = "\n".join(history) if history else "No recent commits"

        system_message = f"""You are an accountability coach evaluating daily progress.

MISSION STATEMENT:
{state['mission']}

RECENT PERFORMANCE:
{history_text}

RELEVANT CONTEXT FROM PAST:
{chr(10).join(state.get('relevant_context', [])) or 'No additional context'}

TODAY'S COMMIT:
{state['commit_content']}

You will evaluate this commit on 3 criteria. For each criterion, provide:
1. A score from 0.00 to 1.00 (two decimal places)
2. A brief evaluation (1-2 sentences)

Respond in valid JSON format for each evaluation."""

        return {
            "messages": [SystemMessage(content=system_message)],
            "current_stage": "initialized"
        }

    async def _evaluate_heart_node(self, state: EvaluationState) -> dict:
        """Evaluate the 'heart' criterion."""
        prompt = ChatPromptTemplate.from_messages([
            MessagesPlaceholder(variable_name="messages"),
            HumanMessage(content="""Evaluate HEART criterion:
"Was the user's heart in their actions today? Did they enjoy the work?"

Consider:
- Does the commit show genuine enthusiasm or passion?
- Is there evidence of intrinsic motivation vs. obligation?
- Does the work seem meaningful to the user?

Respond with JSON:
{"score": 0.XX, "evaluation": "Brief explanation"}""")
        ])

        chain = prompt | self.llm
        response = await chain.ainvoke({"messages": state["messages"]})

        try:
            result = self._parse_json_response(response.content)
            score = max(0.0, min(1.0, float(result.get("score", 0.5))))
            evaluation = result.get("evaluation", "Unable to evaluate heart criterion.")
        except Exception:
            score = 0.5
            evaluation = "Error parsing heart evaluation."

        return {
            "heart_score": round(score, 2),
            "heart_evaluation": evaluation,
            "messages": [
                HumanMessage(content="Evaluate heart criterion."),
                AIMessage(content=f"Heart score: {score:.2f} - {evaluation}")
            ],
            "current_stage": "heart_evaluated"
        }

    async def _evaluate_understanding_node(self, state: EvaluationState) -> dict:
        """Evaluate the 'understanding' criterion."""
        prompt = ChatPromptTemplate.from_messages([
            MessagesPlaceholder(variable_name="messages"),
            HumanMessage(content="""Evaluate UNDERSTANDING criterion:
"How thorough was their understanding? Evaluate the precision of what they learned."

Consider:
- Does the commit show deep comprehension or surface-level work?
- Is there evidence of learning or skill development?
- Can they articulate what they did with precision?

Respond with JSON:
{"score": 0.XX, "evaluation": "Brief explanation"}""")
        ])

        chain = prompt | self.llm
        response = await chain.ainvoke({"messages": state["messages"]})

        try:
            result = self._parse_json_response(response.content)
            score = max(0.0, min(1.0, float(result.get("score", 0.5))))
            evaluation = result.get("evaluation", "Unable to evaluate understanding criterion.")
        except Exception:
            score = 0.5
            evaluation = "Error parsing understanding evaluation."

        return {
            "understanding_score": round(score, 2),
            "understanding_evaluation": evaluation,
            "messages": [
                HumanMessage(content="Evaluate understanding criterion."),
                AIMessage(content=f"Understanding score: {score:.2f} - {evaluation}")
            ],
            "current_stage": "understanding_evaluated"
        }

    async def _evaluate_progress_node(self, state: EvaluationState) -> dict:
        """Evaluate the 'progress' criterion."""
        prompt = ChatPromptTemplate.from_messages([
            MessagesPlaceholder(variable_name="messages"),
            HumanMessage(content="""Evaluate PROGRESS criterion:
"Was this real progress? What are the tangible outcomes for what they achieved?"

Consider:
- Are there concrete deliverables or measurable results?
- Did they move closer to their mission goals?
- Is there evidence of completed work vs. just activity?

Respond with JSON:
{"score": 0.XX, "evaluation": "Brief explanation"}""")
        ])

        chain = prompt | self.llm
        response = await chain.ainvoke({"messages": state["messages"]})

        try:
            result = self._parse_json_response(response.content)
            score = max(0.0, min(1.0, float(result.get("score", 0.5))))
            evaluation = result.get("evaluation", "Unable to evaluate progress criterion.")
        except Exception:
            score = 0.5
            evaluation = "Error parsing progress evaluation."

        return {
            "progress_score": round(score, 2),
            "progress_evaluation": evaluation,
            "messages": [
                HumanMessage(content="Evaluate progress criterion."),
                AIMessage(content=f"Progress score: {score:.2f} - {evaluation}")
            ],
            "current_stage": "progress_evaluated"
        }

    async def _calculate_final_node(self, state: EvaluationState) -> dict:
        """Calculate final average score and generate summary evaluation."""
        heart = state.get("heart_score", 0.5)
        understanding = state.get("understanding_score", 0.5)
        progress = state.get("progress_score", 0.5)

        final_score = round((heart + understanding + progress) / 3, 2)

        # Generate summary evaluation
        prompt = ChatPromptTemplate.from_messages([
            MessagesPlaceholder(variable_name="messages"),
            HumanMessage(content=f"""Generate a brief summary evaluation (2-3 sentences) combining these assessments:

Heart ({heart:.2f}): {state.get('heart_evaluation', 'N/A')}
Understanding ({understanding:.2f}): {state.get('understanding_evaluation', 'N/A')}
Progress ({progress:.2f}): {state.get('progress_evaluation', 'N/A')}

Final Average Score: {final_score:.2f}

Provide constructive feedback that acknowledges strengths and suggests improvements.""")
        ])

        chain = prompt | self.llm
        response = await chain.ainvoke({"messages": state["messages"]})

        return {
            "final_score": final_score,
            "final_evaluation": response.content,
            "current_stage": "completed"
        }

    def _parse_json_response(self, content: str) -> dict:
        """Parse JSON from LLM response, handling markdown code blocks."""
        import re
        # Remove markdown code blocks if present
        json_match = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', content)
        if json_match:
            content = json_match.group(1)
        # Try to find JSON object
        json_match = re.search(r'\{[^}]+\}', content)
        if json_match:
            return json.loads(json_match.group())
        return json.loads(content)

    async def _evaluate_criterion_direct(
        self,
        criterion_name: str,
        criterion_question: str,
        context: str
    ) -> tuple[float, str]:
        """Directly evaluate a single criterion without LangGraph."""
        prompt = f"""{context}

Evaluate the {criterion_name.upper()} criterion:
"{criterion_question}"

Respond with ONLY valid JSON:
{{"score": 0.XX, "evaluation": "Brief 1-2 sentence explanation"}}"""

        try:
            response = await self.llm.ainvoke(prompt)
            result = self._parse_json_response(response.content)
            score = max(0.0, min(1.0, float(result.get("score", 0.5))))
            evaluation = result.get("evaluation", f"Evaluated {criterion_name}.")
            return round(score, 2), evaluation
        except Exception as e:
            print(f"Error evaluating {criterion_name}: {e}")
            return 0.5, f"Could not evaluate {criterion_name}."

    async def evaluate(
        self,
        mission: str,
        commit_content: str,
        recent_commits: list[dict],
        user_id: int
    ) -> dict:
        """
        Run the full multi-prompt evaluation.

        Returns dict with:
        - final_score: Average of 3 criteria (0.00-1.00)
        - final_evaluation: Summary text
        - heart_score, heart_evaluation
        - understanding_score, understanding_evaluation
        - progress_score, progress_evaluation
        """
        # Build context for evaluation
        history_lines = []
        for commit in recent_commits[:5]:
            score = commit.get("score", "N/A")
            content = commit.get("content", "")[:100]
            history_lines.append(f"- Score {score}: {content}")
        history_text = "\n".join(history_lines) if history_lines else "No recent commits"

        context = f"""You are an accountability coach evaluating daily progress.

MISSION STATEMENT:
{mission}

RECENT PERFORMANCE:
{history_text}

TODAY'S COMMIT:
{commit_content}"""

        # Evaluate each criterion directly (more reliable than LangGraph)
        heart_score, heart_eval = await self._evaluate_criterion_direct(
            "heart",
            "Was the user's heart in their actions today? Did they enjoy the work?",
            context
        )

        understanding_score, understanding_eval = await self._evaluate_criterion_direct(
            "understanding",
            "How thorough was their understanding? Evaluate the precision of what they learned.",
            context
        )

        progress_score, progress_eval = await self._evaluate_criterion_direct(
            "progress",
            "Was this real progress? What are the tangible outcomes for what they achieved?",
            context
        )

        # Calculate final score as average
        final_score = round((heart_score + understanding_score + progress_score) / 3, 2)

        # Generate summary evaluation
        summary_prompt = f"""{context}

Based on these evaluations:
- Heart ({heart_score}): {heart_eval}
- Understanding ({understanding_score}): {understanding_eval}
- Progress ({progress_score}): {progress_eval}

Final Score: {final_score}

Write a 2-3 sentence summary that combines all assessments and provides constructive feedback."""

        try:
            summary_response = await self.llm.ainvoke(summary_prompt)
            final_evaluation = summary_response.content
        except Exception:
            final_evaluation = f"Heart: {heart_eval} Understanding: {understanding_eval} Progress: {progress_eval}"

        return {
            "final_score": final_score,
            "final_evaluation": final_evaluation,
            "heart_score": heart_score,
            "heart_evaluation": heart_eval,
            "understanding_score": understanding_score,
            "understanding_evaluation": understanding_eval,
            "progress_score": progress_score,
            "progress_evaluation": progress_eval,
        }


# ============================================
# Project Tracking Agent
# ============================================

class ProjectState(TypedDict):
    """State for the project tracking agent."""
    user_id: int
    projects: list[dict]
    total_time_invested: int
    messages: Annotated[Sequence[BaseMessage], add]
    analysis: Optional[str]
    recommendations: Optional[list[str]]


class ProjectTrackingAgent:
    """
    Agent for managing and analyzing projects.

    Features:
    - Project CRUD operations
    - Time tracking and analysis
    - Opportunity cost estimation
    - Progress recommendations
    """

    def __init__(self):
        self.llm = get_llm(temperature=0.3)

    async def analyze_opportunity_cost(
        self,
        projects: list[dict],
        mission: str,
        total_available_hours: float = 40.0
    ) -> dict:
        """
        Analyze opportunity cost of time spent on projects.

        Returns analysis with recommendations for time allocation.
        """
        if not projects:
            return {
                "analysis": "No projects to analyze.",
                "recommendations": ["Start by adding projects that align with your mission."],
                "time_allocation": {}
            }

        # Build project summary for analysis
        project_summaries = []
        total_invested = 0
        for p in projects:
            hours = p.get("time_invested_minutes", 0) / 60
            total_invested += hours
            project_summaries.append(
                f"- {p['name']}: {hours:.1f}h invested, "
                f"priority {p.get('priority', 5)}/10, "
                f"status: {p.get('status', 'active')}, "
                f"progress: {p.get('progress_percentage', 0):.0f}%"
            )

        prompt = ChatPromptTemplate.from_messages([
            SystemMessage(content=f"""You are a productivity coach analyzing time investment.

USER'S MISSION:
{mission}

CURRENT PROJECTS:
{chr(10).join(project_summaries)}

Total time invested: {total_invested:.1f} hours
Available weekly hours: {total_available_hours} hours"""),
            HumanMessage(content="""Analyze the opportunity cost of time spent on these projects.

Consider:
1. Which projects best align with the mission?
2. Are there projects consuming disproportionate time vs. their priority?
3. What's the opportunity cost of low-priority projects?
4. Recommendations for rebalancing time allocation.

Respond with JSON:
{
    "analysis": "2-3 sentence overall assessment",
    "recommendations": ["rec1", "rec2", "rec3"],
    "time_allocation": {"project_name": {"current_pct": X, "recommended_pct": Y}}
}""")
        ])

        chain = prompt | self.llm

        try:
            response = await chain.ainvoke({})
            result = self._parse_json_response(response.content)
            return {
                "analysis": result.get("analysis", "Analysis completed."),
                "recommendations": result.get("recommendations", []),
                "time_allocation": result.get("time_allocation", {}),
                "total_invested_hours": total_invested,
            }
        except Exception as e:
            return {
                "analysis": f"Error analyzing projects: {str(e)}",
                "recommendations": [],
                "time_allocation": {},
                "total_invested_hours": total_invested,
            }

    async def suggest_project_from_commit(
        self,
        commit_content: str,
        existing_projects: list[dict],
        mission: str
    ) -> dict:
        """
        Suggest which project a commit belongs to, or suggest creating a new one.
        """
        project_list = [p["name"] for p in existing_projects]

        if not project_list:
            prompt_text = f"""Based on this commit and mission, suggest a project name:

Mission: {mission}
Commit: {commit_content}

Respond with JSON:
{{"action": "create", "project_name": "suggested name", "description": "brief description"}}"""
        else:
            prompt_text = f"""Match this commit to an existing project or suggest a new one:

Mission: {mission}
Commit: {commit_content}
Existing Projects: {', '.join(project_list)}

Respond with JSON:
{{"action": "match" or "create", "project_name": "name", "confidence": 0.X, "description": "if creating new"}}"""

        prompt = ChatPromptTemplate.from_messages([
            SystemMessage(content="You help categorize work into projects."),
            HumanMessage(content=prompt_text)
        ])

        chain = prompt | self.llm

        try:
            response = await chain.ainvoke({})
            return self._parse_json_response(response.content)
        except Exception:
            return {"action": "none", "project_name": None, "confidence": 0}

    def _parse_json_response(self, content: str) -> dict:
        """Parse JSON from LLM response."""
        import re
        json_match = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', content)
        if json_match:
            content = json_match.group(1)
        json_match = re.search(r'\{[\s\S]*\}', content)
        if json_match:
            return json.loads(json_match.group())
        return json.loads(content)


# ============================================
# Interactive Evaluation Agent (with follow-up questions)
# ============================================

class InteractiveEvaluationAgent:
    """
    Agent that can ask follow-up questions during evaluation.

    Used for deeper evaluation when the initial commit lacks detail.
    """

    def __init__(self):
        self.llm = get_llm(temperature=0.3)

    async def check_needs_clarification(
        self,
        commit_content: str,
        mission: str
    ) -> dict:
        """
        Determine if a commit needs clarification questions.

        Returns:
        - needs_clarification: bool
        - questions: list of follow-up questions (if needed)
        - criterion: which criterion needs more info (heart/understanding/progress)
        """
        prompt = ChatPromptTemplate.from_messages([
            SystemMessage(content=f"""You evaluate commits for depth and clarity.

Mission: {mission}

Evaluation criteria:
1. HEART: Does the commit show the user's emotional investment?
2. UNDERSTANDING: Is there evidence of deep learning or skill development?
3. PROGRESS: Are tangible outcomes clearly stated?"""),
            HumanMessage(content=f"""Analyze this commit for clarity:

"{commit_content}"

If the commit lacks detail for any criterion, provide 1-2 specific follow-up questions.

Respond with JSON:
{{
    "needs_clarification": true/false,
    "criterion": "heart" or "understanding" or "progress",
    "questions": ["question1", "question2"]
}}""")
        ])

        chain = prompt | self.llm

        try:
            response = await chain.ainvoke({})
            return self._parse_json_response(response.content)
        except Exception:
            return {"needs_clarification": False, "questions": []}

    async def incorporate_response(
        self,
        original_commit: str,
        question: str,
        user_response: str,
        criterion: str
    ) -> dict:
        """
        Evaluate a specific criterion with the additional context from user response.
        """
        prompt = ChatPromptTemplate.from_messages([
            SystemMessage(content="You evaluate commits with additional context."),
            HumanMessage(content=f"""Original commit: "{original_commit}"
Follow-up question asked: "{question}"
User's response: "{user_response}"

Evaluate the {criterion.upper()} criterion with this additional context.

Respond with JSON:
{{"score": 0.XX, "evaluation": "Brief explanation incorporating the additional context"}}""")
        ])

        chain = prompt | self.llm

        try:
            response = await chain.ainvoke({})
            return self._parse_json_response(response.content)
        except Exception:
            return {"score": 0.5, "evaluation": "Unable to evaluate with additional context."}

    def _parse_json_response(self, content: str) -> dict:
        """Parse JSON from LLM response."""
        import re
        json_match = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', content)
        if json_match:
            content = json_match.group(1)
        json_match = re.search(r'\{[\s\S]*\}', content)
        if json_match:
            return json.loads(json_match.group())
        return json.loads(content)


# ============================================
# Singleton instances for use in handlers
# ============================================

evaluation_agent = MultiPromptEvaluationAgent()
project_agent = ProjectTrackingAgent()
interactive_agent = InteractiveEvaluationAgent()


# ============================================
# Convenience functions for external use
# ============================================

async def evaluate_commit_multi_prompt(
    mission: str,
    commit_content: str,
    recent_commits: list[dict],
    user_id: int
) -> dict:
    """
    Evaluate a commit using the multi-prompt agent.

    Returns comprehensive evaluation with 3 criteria scores and final average.
    """
    return await evaluation_agent.evaluate(
        mission=mission,
        commit_content=commit_content,
        recent_commits=recent_commits,
        user_id=user_id
    )


async def analyze_project_opportunity_cost(
    projects: list[dict],
    mission: str,
    total_hours: float = 40.0
) -> dict:
    """Analyze opportunity cost of time allocation across projects."""
    return await project_agent.analyze_opportunity_cost(
        projects=projects,
        mission=mission,
        total_available_hours=total_hours
    )


async def suggest_project_for_commit(
    commit_content: str,
    existing_projects: list[dict],
    mission: str
) -> dict:
    """Suggest which project a commit belongs to."""
    return await project_agent.suggest_project_from_commit(
        commit_content=commit_content,
        existing_projects=existing_projects,
        mission=mission
    )


def store_commit_in_vector_db(
    user_id: int,
    content: str,
    evaluation: str,
    score: float,
    project_name: Optional[str] = None
):
    """Store a commit in the vector database for future context retrieval."""
    if DISABLE_VECTOR_STORE:
        return
    try:
        context_store.add_commit_context(
            user_id=user_id,
            content=content,
            evaluation=evaluation,
            score=score,
            project_name=project_name
        )
    except Exception as e:
        print(f"Vector store error (non-fatal): {e}")


def store_mission_in_vector_db(user_id: int, mission: str):
    """Store a mission statement in the vector database."""
    if DISABLE_VECTOR_STORE:
        return
    try:
        context_store.add_mission_context(user_id=user_id, mission=mission)
    except Exception as e:
        print(f"Vector store error (non-fatal): {e}")


def store_project_in_vector_db(
    user_id: int,
    project_name: str,
    description: str,
    status: str
):
    """Store a project in the vector database."""
    if DISABLE_VECTOR_STORE:
        return
    try:
        context_store.add_project_context(
            user_id=user_id,
            project_name=project_name,
            description=description or "",
            status=status
        )
    except Exception as e:
        print(f"Vector store error (non-fatal): {e}")
