"""AI-powered endpoints, backed by ai_engine.py / Ollama."""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session, SQLModel, select

import ai_engine
from ai_engine import AIError
from database import get_session, log_activity, next_position_in_column
from models import Board, BoardColumn, Task, TaskRead

router = APIRouter(prefix="/ai", tags=["ai"])


# ---------------------------------------------------------------------------
# Request / response schemas
# ---------------------------------------------------------------------------
class CreateTaskAIRequest(SQLModel):
    text: str
    board_id: str
    column_id: Optional[str] = None


class SOPToBoardRequest(SQLModel):
    sop_text: str
    board_id: str
    column_id: Optional[str] = None


class SuggestPriorityRequest(SQLModel):
    board_id: str


class PrioritySuggestion(SQLModel):
    id: str
    title: str
    suggested_priority: str
    reasoning: str


class SummarizeBoardRequest(SQLModel):
    board_id: str


class SummarizeBoardResponse(SQLModel):
    summary: str


class GenerateSubtasksRequest(SQLModel):
    task_id: str


class GenerateSubtasksResponse(SQLModel):
    subtasks: List[str]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _resolve_column(session: Session, board: Board, column_id: Optional[str]) -> BoardColumn:
    """Return the target column for a new task: the given one, or the board's
    first column (lowest position) if none was specified."""
    if column_id:
        column = session.get(BoardColumn, column_id)
        if not column or column.board_id != board.id:
            raise HTTPException(status_code=404, detail="Column not found on this board")
        return column

    column = session.exec(
        select(BoardColumn).where(BoardColumn.board_id == board.id).order_by(BoardColumn.position)
    ).first()
    if not column:
        raise HTTPException(status_code=400, detail="Board has no columns")
    return column


def _board_task_contexts(session: Session, board: Board) -> List[dict]:
    tasks = session.exec(select(Task).where(Task.board_id == board.id)).all()
    columns = session.exec(select(BoardColumn).where(BoardColumn.board_id == board.id)).all()
    column_map = {column.id: column.name for column in columns}

    return [
        ai_engine.build_task_context(task, column_map.get(task.column_id, "Unknown"))
        for task in tasks
    ]


# ---------------------------------------------------------------------------
# 5.1 Natural Language Task Creation
# ---------------------------------------------------------------------------
@router.post("/create-task", response_model=TaskRead, status_code=status.HTTP_201_CREATED)
def create_task_from_text(payload: CreateTaskAIRequest, session: Session = Depends(get_session)):
    board = session.get(Board, payload.board_id)
    if not board:
        raise HTTPException(status_code=404, detail="Board not found")

    column = _resolve_column(session, board, payload.column_id)

    try:
        extracted = ai_engine.extract_task_from_text(payload.text)
    except AIError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    task = Task(
        board_id=board.id,
        column_id=column.id,
        title=extracted["title"],
        priority=extracted["priority"],
        deadline=extracted["deadline"],
        assignee=extracted["assignee"],
        position=next_position_in_column(session, column.id),
    )
    session.add(task)
    session.commit()
    session.refresh(task)

    log_activity(session, "task", task.id, "created", {"title": task.title, "source": "ai"})
    return task


# ---------------------------------------------------------------------------
# 5.2 SOP to Board Converter
# ---------------------------------------------------------------------------
@router.post("/sop-to-board", response_model=List[TaskRead], status_code=status.HTTP_201_CREATED)
def sop_to_board(payload: SOPToBoardRequest, session: Session = Depends(get_session)):
    board = session.get(Board, payload.board_id)
    if not board:
        raise HTTPException(status_code=404, detail="Board not found")

    column = _resolve_column(session, board, payload.column_id)

    try:
        extracted_tasks = ai_engine.sop_to_tasks(payload.sop_text)
    except AIError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    start_position = next_position_in_column(session, column.id)
    created_tasks = []
    for offset, item in enumerate(extracted_tasks):
        task = Task(
            board_id=board.id,
            column_id=column.id,
            title=item["title"],
            description=item["description"],
            deadline=item["deadline"],
            position=start_position + offset,
        )
        session.add(task)
        created_tasks.append(task)

    session.commit()
    for task in created_tasks:
        session.refresh(task)

    log_activity(session, "board", board.id, "sop_converted", {"count": len(created_tasks)})
    return created_tasks


# ---------------------------------------------------------------------------
# 5.3 Smart Priority Suggestions
# ---------------------------------------------------------------------------
@router.post("/suggest-priority", response_model=List[PrioritySuggestion])
def suggest_priority(payload: SuggestPriorityRequest, session: Session = Depends(get_session)):
    board = session.get(Board, payload.board_id)
    if not board:
        raise HTTPException(status_code=404, detail="Board not found")

    contexts = _board_task_contexts(session, board)

    try:
        return ai_engine.suggest_priorities(contexts)
    except AIError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# 5.4 Project Status Summary
# ---------------------------------------------------------------------------
@router.post("/summarize-board", response_model=SummarizeBoardResponse)
def summarize_board(payload: SummarizeBoardRequest, session: Session = Depends(get_session)):
    board = session.get(Board, payload.board_id)
    if not board:
        raise HTTPException(status_code=404, detail="Board not found")

    contexts = _board_task_contexts(session, board)

    try:
        summary = ai_engine.summarize_board(board.name, contexts)
    except AIError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return SummarizeBoardResponse(summary=summary)


# ---------------------------------------------------------------------------
# 5.5 Auto-generate Subtasks
# ---------------------------------------------------------------------------
@router.post("/generate-subtasks", response_model=GenerateSubtasksResponse)
def generate_subtasks(payload: GenerateSubtasksRequest, session: Session = Depends(get_session)):
    task = session.get(Task, payload.task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    try:
        subtasks = ai_engine.generate_subtasks(task.title, task.description)
    except AIError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return GenerateSubtasksResponse(subtasks=subtasks)
