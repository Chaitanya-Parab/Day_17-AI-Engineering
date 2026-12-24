"""Gemini-powered goal decomposition with strict structured validation."""

from google import genai
from google.genai import errors, types

from models import Plan

DEFAULT_MODEL = "gemini-3.5-flash-lite"


def _plan_response_schema() -> types.Schema:
    task_schema = types.Schema(
        type=types.Type.OBJECT,
        properties={
            "id": types.Schema(type=types.Type.STRING),
            "title": types.Schema(type=types.Type.STRING),
            "description": types.Schema(type=types.Type.STRING),
            "dependencies": types.Schema(
                type=types.Type.ARRAY,
                items=types.Schema(type=types.Type.STRING),
            ),
            "expected_output": types.Schema(type=types.Type.STRING),
            "status": types.Schema(
                type=types.Type.STRING,
                enum=["pending"],
            ),
            "requires_approval": types.Schema(type=types.Type.BOOLEAN),
            "critical": types.Schema(type=types.Type.BOOLEAN),
        },
        required=[
            "id",
            "title",
            "description",
            "dependencies",
            "expected_output",
            "status",
            "requires_approval",
            "critical",
        ],
    )
    return types.Schema(
        type=types.Type.OBJECT,
        properties={
            "goal": types.Schema(type=types.Type.STRING),
            "tasks": types.Schema(
                type=types.Type.ARRAY,
                items=task_schema,
            ),
        },
        required=["goal", "tasks"],
    )


def create_plan(goal: str, api_key: str, model: str = DEFAULT_MODEL) -> Plan:
    """Ask Gemini for a dependency-aware plan, then validate the full graph."""
    normalized_goal = goal.strip()
    if not normalized_goal:
        raise ValueError("Enter a goal before generating a plan.")
    if not api_key.strip():
        raise ValueError("Set GEMINI_API_KEY in your environment or Streamlit secrets.")

    prompt = f"""
Break the user's goal into 3 to 10 small, actionable tasks.
Return only the requested structured plan. Give every task a unique ID such as
"task_1". Dependencies must refer to IDs in this plan, and tasks must form a
valid acyclic dependency graph. Use an empty dependency list when appropriate.
Set every new task status to "pending".

The application only provides local simulated task execution. Do not propose
sending messages, emails, or notifications; changing external accounts; making
purchases; contacting people; running code or shell commands; or writing files.
Describe safe planning, drafting, learning, or recommendation work instead.
Set requires_approval to true only when a local simulated decision should pause
for explicit human approval. Set critical to true only for a task whose failure
should stop the plan.

User goal:
{normalized_goal}
""".strip()

    client = genai.Client(api_key=api_key)
    try:
        response = client.models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=_plan_response_schema(),
                temperature=0.2,
            ),
        )
    except errors.APIError as exc:
        raise RuntimeError(f"Gemini could not generate a plan: {exc}") from exc

    if not response.text:
        raise RuntimeError("Gemini returned an empty response. Please try again.")
    return Plan.model_validate_json(response.text)
