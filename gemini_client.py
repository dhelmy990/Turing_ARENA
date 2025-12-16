import json
import re
import google.generativeai as genai
from config import GEMINI_API_KEY, SCORING_RUBRIC

# Configure Gemini
genai.configure(api_key=GEMINI_API_KEY)


for model in genai.list_models():
    print(f"Model: {model.name}")
    print(f"  Supported methods: {model.supported_generation_methods}")
    print()

# Gemini 1.5 Flash (fast and cost-effective)
model = genai.GenerativeModel("models/gemini-2.5-flash-lite")




def build_evaluation_prompt(
    mission: str,
    recent_commits: list[dict],
    today_commit: str,
) -> str:
    """Build the prompt for evaluating a commit."""

    # Format recent commits history
    history_lines = []
    for commit in recent_commits[:7]:  # Last 7 commits
        score = commit.get("score", "N/A")
        content = commit.get("content", "")[:100]  # Truncate for context
        date_str = commit.get("committed_at", "")[:10]
        history_lines.append(f"  - [{date_str}] Score: {score} - {content}")

    history_text = "\n".join(history_lines) if history_lines else "  No previous commits"

    prompt = f"""You are an accountability coach evaluating daily progress reports.

MISSION STATEMENT:
{mission if mission else "No mission statement set yet."}

SCORING RUBRIC (score must be between 0.0 and 1.0):
{SCORING_RUBRIC}

PAST PERFORMANCE (recent commits):
{history_text}

TODAY'S COMMIT:
{today_commit}

Based on:
1. How well today's activities align with the mission statement
2. The level of effort and productivity described
3. Progress compared to recent performance
4. Consistency and momentum

Evaluate this commit and provide a score.

IMPORTANT: Respond ONLY with valid JSON in this exact format:
{{"score": 0.XX, "evaluation": "Brief 1-2 sentence explanation of the score"}}

Do not include any text before or after the JSON."""

    return prompt


async def evaluate_commit(
    mission: str,
    recent_commits: list[dict],
    today_commit: str,
) -> dict:
    """
    Evaluate a commit using Gemini and return score + evaluation.

    Returns:
        dict with 'score' (float 0-1) and 'evaluation' (str)
    """
    prompt = build_evaluation_prompt(mission, recent_commits, today_commit)

    try:
        response = await model.generate_content_async(prompt)
        response_text = response.text.strip()

        # Try to parse JSON from response
        # Sometimes the model adds markdown code blocks
        json_match = re.search(r'\{[^}]+\}', response_text)
        if json_match:
            result = json.loads(json_match.group())
        else:
            result = json.loads(response_text)

        # Validate and clamp score
        score = float(result.get("score", 0.5))
        score = max(0.0, min(1.0, score))  # Clamp between 0 and 1

        evaluation = result.get("evaluation", "No evaluation provided.")

        return {
            "score": round(score, 2),
            "evaluation": evaluation,
        }

    except json.JSONDecodeError:
        # If JSON parsing fails, try to extract score from text
        try:
            score_match = re.search(r'(\d+\.?\d*)', response_text)
            if score_match:
                score = float(score_match.group(1))
                if score > 1:
                    score = score / 100  # Handle percentage format
                return {
                    "score": round(max(0.0, min(1.0, score)), 2),
                    "evaluation": "Score extracted from response (parsing issue).",
                }
        except Exception:
            pass

        return {
            "score": 0.5,
            "evaluation": "Unable to parse evaluation. Default score assigned.",
        }

    except Exception as e:
        return {
            "score": 0,
            "evaluation": f"Evaluation error: {str(e)[:100]}",
        }
