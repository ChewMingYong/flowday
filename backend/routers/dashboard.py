"""Analytics and reporting endpoints."""

from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from database import get_session
from models import (
    ActivityLog,
    ActivityLogRead,
    Board,
    BoardColumn,
    Priority,
    Task,
    TaskRead,
    is_done_column,
)

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


def _filtered_tasks(
    session: Session, workspace_id: Optional[str], board_id: Optional[str]
) -> List[Task]:
    statement = select(Task)
    if board_id:
        statement = statement.where(Task.board_id == board_id)
    elif workspace_id:
        board_ids = session.exec(
            select(Board.id).where(Board.workspace_id == workspace_id)
        ).all()
        statement = statement.where(Task.board_id.in_(board_ids))
    return session.exec(statement).all()


@router.get("/stats")
def get_stats(
    workspace_id: Optional[str] = None,
    board_id: Optional[str] = None,
    session: Session = Depends(get_session),
):
    tasks = _filtered_tasks(session, workspace_id, board_id)
    columns = session.exec(select(BoardColumn)).all()
    column_map = {column.id: column for column in columns}

    by_priority = {priority.value: 0 for priority in Priority}
    column_counts: dict[str, int] = {}
    completed_count = 0
    overdue_count = 0
    today = date.today()

    for task in tasks:
        by_priority[task.priority.value] += 1
        column_counts[task.column_id] = column_counts.get(task.column_id, 0) + 1

        column = column_map.get(task.column_id)
        done = bool(column) and is_done_column(column.name)
        if done:
            completed_count += 1
        if task.deadline and task.deadline < today and not done:
            overdue_count += 1

    by_column = [
        {
            "column_id": column_id,
            "column_name": column_map[column_id].name if column_id in column_map else "Unknown",
            "count": count,
        }
        for column_id, count in column_counts.items()
    ]

    return {
        "total_tasks": len(tasks),
        "completed_count": completed_count,
        "overdue_count": overdue_count,
        "by_priority": by_priority,
        "by_column": by_column,
    }


@router.get("/activity", response_model=List[ActivityLogRead])
def get_activity(limit: int = 20, session: Session = Depends(get_session)):
    statement = select(ActivityLog).order_by(ActivityLog.created_at.desc()).limit(limit)
    return session.exec(statement).all()


@router.get("/overdue", response_model=List[TaskRead])
def get_overdue_tasks(
    workspace_id: Optional[str] = None,
    board_id: Optional[str] = None,
    session: Session = Depends(get_session),
):
    today = date.today()
    tasks = _filtered_tasks(session, workspace_id, board_id)

    columns = session.exec(select(BoardColumn)).all()
    done_column_ids = {column.id for column in columns if is_done_column(column.name)}

    return [
        task
        for task in tasks
        if task.deadline and task.deadline < today and task.column_id not in done_column_ids
    ]
