"""Task CRUD, move (drag-and-drop), and comment endpoints."""

from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session, select

from database import get_session, log_activity, next_position_in_column
from models import (
    Board,
    BoardColumn,
    Comment,
    CommentCreate,
    CommentRead,
    Task,
    TaskCreate,
    TaskMove,
    TaskRead,
    TaskUpdate,
)

router = APIRouter(prefix="/tasks", tags=["tasks"])


# ---------------------------------------------------------------------------
# Task CRUD
# ---------------------------------------------------------------------------
@router.get("", response_model=List[TaskRead])
def list_tasks(board_id: Optional[str] = None, session: Session = Depends(get_session)):
    statement = select(Task)
    if board_id:
        statement = statement.where(Task.board_id == board_id)
    statement = statement.order_by(Task.column_id, Task.position)
    return session.exec(statement).all()


@router.post("", response_model=TaskRead, status_code=status.HTTP_201_CREATED)
def create_task(payload: TaskCreate, session: Session = Depends(get_session)):
    board = session.get(Board, payload.board_id)
    if not board:
        raise HTTPException(status_code=404, detail="Board not found")

    column = session.get(BoardColumn, payload.column_id)
    if not column or column.board_id != payload.board_id:
        raise HTTPException(status_code=404, detail="Column not found on this board")

    next_position = next_position_in_column(session, payload.column_id)
    task = Task(**payload.model_dump(), position=next_position)
    session.add(task)
    session.commit()
    session.refresh(task)

    log_activity(
        session, "task", task.id, "created",
        {"title": task.title, "board_id": task.board_id},
    )
    return task


@router.put("/{task_id}", response_model=TaskRead)
def update_task(task_id: str, payload: TaskUpdate, session: Session = Depends(get_session)):
    task = session.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(task, field, value)
    task.updated_at = datetime.utcnow()

    session.add(task)
    session.commit()
    session.refresh(task)

    log_activity(session, "task", task.id, "updated", updates)
    return task


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task_id: str, session: Session = Depends(get_session)):
    task = session.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    comments = session.exec(select(Comment).where(Comment.task_id == task_id)).all()
    for comment in comments:
        session.delete(comment)
    session.flush()

    task_title = task.title
    session.delete(task)
    session.commit()

    log_activity(session, "task", task_id, "deleted", {"title": task_title})


# ---------------------------------------------------------------------------
# Move (drag-and-drop reordering)
# ---------------------------------------------------------------------------
@router.patch("/{task_id}/move", response_model=TaskRead)
def move_task(task_id: str, payload: TaskMove, session: Session = Depends(get_session)):
    task = session.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    new_column = session.get(BoardColumn, payload.column_id)
    if not new_column or new_column.board_id != task.board_id:
        raise HTTPException(status_code=404, detail="Column not found on this board")

    old_column_id = task.column_id
    old_position = task.position
    new_column_id = payload.column_id
    new_position = payload.position

    if old_column_id == new_column_id:
        if new_position > old_position:
            shifted = session.exec(
                select(Task)
                .where(Task.column_id == old_column_id)
                .where(Task.position > old_position)
                .where(Task.position <= new_position)
                .where(Task.id != task_id)
            ).all()
            for t in shifted:
                t.position -= 1
                session.add(t)
        elif new_position < old_position:
            shifted = session.exec(
                select(Task)
                .where(Task.column_id == old_column_id)
                .where(Task.position >= new_position)
                .where(Task.position < old_position)
                .where(Task.id != task_id)
            ).all()
            for t in shifted:
                t.position += 1
                session.add(t)
    else:
        # Close the gap left behind in the old column.
        for t in session.exec(
            select(Task)
            .where(Task.column_id == old_column_id)
            .where(Task.position > old_position)
        ).all():
            t.position -= 1
            session.add(t)

        # Open up space in the new column.
        for t in session.exec(
            select(Task)
            .where(Task.column_id == new_column_id)
            .where(Task.position >= new_position)
        ).all():
            t.position += 1
            session.add(t)

    task.column_id = new_column_id
    task.position = new_position
    task.updated_at = datetime.utcnow()

    session.add(task)
    session.commit()
    session.refresh(task)

    log_activity(
        session, "task", task.id, "moved",
        {"title": task.title, "from_column": old_column_id, "to_column": new_column_id},
    )
    return task


# ---------------------------------------------------------------------------
# Comments
# ---------------------------------------------------------------------------
@router.get("/{task_id}/comments", response_model=List[CommentRead])
def list_comments(task_id: str, session: Session = Depends(get_session)):
    task = session.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    statement = select(Comment).where(Comment.task_id == task_id).order_by(Comment.created_at)
    return session.exec(statement).all()


@router.post("/{task_id}/comments", response_model=CommentRead, status_code=status.HTTP_201_CREATED)
def create_comment(task_id: str, payload: CommentCreate, session: Session = Depends(get_session)):
    task = session.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    comment = Comment(task_id=task_id, author=payload.author, content=payload.content)
    session.add(comment)
    session.commit()
    session.refresh(comment)

    log_activity(session, "task", task_id, "commented", {"author": comment.author})
    return comment
