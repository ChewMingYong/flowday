"""All Ollama LLM calls: natural language task creation, SOP conversion,
priority suggestions, board summaries, and subtask generation."""

import json
from datetime import date, datetime
from typing import List, Optional

import ollama

from config import settings
from models import Priority, Task

_client = ollama.Client(host=settings.OLLAMA_BASE_URL)


class AIError(Exception):
    """Raised when the AI engine fails to produce a usable response."""


# ---------------------------------------------------------------------------
# Core helpers
# ---------------------------------------------------------------------------
def _chat_json(system_prompt: str, user_prompt: str) -> dict:
    """Send a chat request to Ollama, requesting a JSON-formatted reply."""
    try:
        response = _client.chat(
            model=settings.LLM_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            format="json",
            options={"temperature": 0.2},
        )
    except Exception as exc:
        raise AIError(f"Could not reach Ollama at {settings.OLLAMA_BASE_URL}: {exc}") from exc

    content = response.get("message", {}).get("content", "")
    if not content.strip():
        raise AIError("AI returned an empty response")

    try:
        return json.loads(content)
    except json.JSONDecodeError as exc:
        raise AIError(f"AI returned invalid JSON: {content!r}") from exc


def _coerce_priority(value: object) -> str:
    if isinstance(value, str) and value.lower() in {p.value for p in Priority}:
        return value.lower()
    return Priority.medium.value


def _coerce_date(value: object) -> Optional[date]:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        return None


def _coerce_optional_str(value: object) -> Optional[str]:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def build_task_context(task: Task, column_name: str) -> dict:
    """Compact representation of a task for inclusion in AI prompts."""
    days_since_update = (datetime.utcnow() - task.updated_at).days
    return {
        "id": task.id,
        "title": task.title,
        "status": column_name,
        "priority": task.priority.value,
        "deadline": task.deadline.isoformat() if task.deadline else None,
        "assignee": task.assignee,
        "days_since_update": days_since_update,
    }


# ---------------------------------------------------------------------------
# 5.1 Natural Language Task Creation
# ---------------------------------------------------------------------------
def extract_task_from_text(text: str) -> dict:
    today = date.today()
    system_prompt = (
        "You are a project management assistant. Extract a single task from the "
        "user's natural language request and respond with ONLY a JSON object with "
        "these keys: title (string), priority (one of: low, medium, high, critical), "
        "deadline (string in YYYY-MM-DD format, or null), assignee (string or null). "
        f"Today's date is {today.isoformat()} ({today.strftime('%A')}). Resolve "
        "relative dates such as 'Friday', 'next Monday', or 'tomorrow' to absolute "
        "dates based on today's date. If no priority is mentioned, use 'medium'. "
        "If no deadline is mentioned, use null. If no assignee is mentioned, use null."
    )
    data = _chat_json(system_prompt, text)

    return {
        "title": _coerce_optional_str(data.get("title")) or text.strip(),
        "priority": _coerce_priority(data.get("priority")),
        "deadline": _coerce_date(data.get("deadline")),
        "assignee": _coerce_optional_str(data.get("assignee")),
    }


# ---------------------------------------------------------------------------
# 5.2 SOP to Board Converter
# ---------------------------------------------------------------------------
def sop_to_tasks(sop_text: str) -> List[dict]:
    today = date.today()
    system_prompt = (
        "You are a project management assistant. The user will paste a Standard "
        "Operating Procedure (SOP) as a numbered or bulleted list of steps. Convert "
        "each step into a task, preserving the order of the steps. Respond with ONLY "
        "a JSON object with a single key 'tasks', whose value is an array of objects "
        "with keys: title (short string), description (string; if a step logically "
        "depends on a previous step, mention that dependency here), deadline (string "
        f"in YYYY-MM-DD format, or null). Today's date is {today.isoformat()}. Suggest "
        "logical sequential deadlines spaced a few days apart, starting from today."
    )
    data = _chat_json(system_prompt, sop_text)

    raw_tasks = data.get("tasks")
    if not isinstance(raw_tasks, list):
        raise AIError("AI response did not contain a 'tasks' array")

    tasks = []
    for item in raw_tasks:
        if not isinstance(item, dict):
            continue
        title = _coerce_optional_str(item.get("title"))
        if not title:
            continue
        tasks.append(
            {
                "title": title,
                "description": _coerce_optional_str(item.get("description")) or "",
                "deadline": _coerce_date(item.get("deadline")),
            }
        )

    if not tasks:
        raise AIError("AI did not return any tasks")
    return tasks


# ---------------------------------------------------------------------------
# 5.3 Smart Priority Suggestions
# ---------------------------------------------------------------------------
def suggest_priorities(tasks: List[dict]) -> List[dict]:
    if not tasks:
        return []

    today = date.today()
    system_prompt = (
        "You are a project management assistant analysing a kanban board. You will "
        "receive a JSON array of tasks, each with: id, title, status (the column "
        "name), priority, deadline (YYYY-MM-DD or null), assignee, and "
        f"days_since_update. Today's date is {today.isoformat()}. Flag any task with "
        "a deadline before today as critical. Highlight tasks that appear blocked or "
        "stalled (status suggests active work, e.g. 'In Progress', but "
        "days_since_update is high). Respond with ONLY a JSON object with key "
        "'suggestions': an array, ordered from highest to lowest recommended "
        "priority, where each item has: id (string, copied from the input), title "
        "(string), suggested_priority (one of: low, medium, high, critical), and "
        "reasoning (a short string explaining the recommendation)."
    )
    user_prompt = json.dumps({"tasks": tasks})
    data = _chat_json(system_prompt, user_prompt)

    raw_suggestions = data.get("suggestions")
    if not isinstance(raw_suggestions, list):
        raise AIError("AI response did not contain a 'suggestions' array")

    suggestions = []
    for item in raw_suggestions:
        if not isinstance(item, dict):
            continue
        task_id = _coerce_optional_str(item.get("id"))
        if not task_id:
            continue
        suggestions.append(
            {
                "id": task_id,
                "title": _coerce_optional_str(item.get("title")) or "",
                "suggested_priority": _coerce_priority(item.get("suggested_priority")),
                "reasoning": _coerce_optional_str(item.get("reasoning")) or "",
            }
        )
    return suggestions


# ---------------------------------------------------------------------------
# 5.4 Project Status Summary
# ---------------------------------------------------------------------------
def summarize_board(board_name: str, tasks: List[dict]) -> str:
    today = date.today()
    system_prompt = (
        "You are a project management assistant. You will receive the name of a "
        "kanban board and a JSON array of its tasks (id, title, status, priority, "
        "deadline, assignee, days_since_update). Write a short status summary "
        "(3-5 sentences) covering: the total number of tasks, how many are "
        f"completed / in progress / overdue (today is {today.isoformat()}), the "
        "single highest-risk item and why, and a recommended focus. Respond with "
        "ONLY a JSON object with a single key 'summary' containing the summary as "
        "a plain text string."
    )
    user_prompt = json.dumps({"board_name": board_name, "tasks": tasks})
    data = _chat_json(system_prompt, user_prompt)

    summary = _coerce_optional_str(data.get("summary"))
    if not summary:
        raise AIError("AI did not return a summary")
    return summary


# ---------------------------------------------------------------------------
# 5.5 Auto-generate Subtasks
# ---------------------------------------------------------------------------
def generate_subtasks(title: str, description: Optional[str] = None) -> List[str]:
    system_prompt = (
        "You are a project management assistant. Break the given task down into "
        "4 to 8 concrete, actionable subtasks. Respond with ONLY a JSON object with "
        "a single key 'subtasks': an array of short subtask title strings."
    )
    user_prompt = title if not description else f"{title}\n\n{description}"
    data = _chat_json(system_prompt, user_prompt)

    raw_subtasks = data.get("subtasks")
    if not isinstance(raw_subtasks, list):
        raise AIError("AI response did not contain a 'subtasks' array")

    subtasks = [s.strip() for s in raw_subtasks if isinstance(s, str) and s.strip()]
    if not subtasks:
        raise AIError("AI did not return any subtasks")
    return subtasks
