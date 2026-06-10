"""Board CRUD endpoints + board column management."""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session, select

from database import delete_board_cascade, delete_column_cascade, get_session, log_activity
from models import (
    Board,
    BoardColumn,
    BoardColumnCreate,
    BoardColumnRead,
    BoardColumnUpdate,
    BoardCreate,
    BoardRead,
    BoardUpdate,
    Workspace,
)

router = APIRouter(prefix="/boards", tags=["boards"])

DEFAULT_COLUMNS = [
    {"name": "To Do", "color": "#64748b"},
    {"name": "In Progress", "color": "#f59e0b"},
    {"name": "Review", "color": "#6366f1"},
    {"name": "Done", "color": "#22c55e"},
]


# ---------------------------------------------------------------------------
# Boards
# ---------------------------------------------------------------------------
@router.get("", response_model=List[BoardRead])
def list_boards(workspace_id: Optional[str] = None, session: Session = Depends(get_session)):
    statement = select(Board)
    if workspace_id:
        statement = statement.where(Board.workspace_id == workspace_id)
    return session.exec(statement).all()


@router.post("", response_model=BoardRead, status_code=status.HTTP_201_CREATED)
def create_board(payload: BoardCreate, session: Session = Depends(get_session)):
    workspace = session.get(Workspace, payload.workspace_id)
    if not workspace:
        raise HTTPException(status_code=404, detail="Workspace not found")

    board = Board.model_validate(payload)
    session.add(board)
    session.commit()
    session.refresh(board)

    for position, column_def in enumerate(DEFAULT_COLUMNS):
        session.add(
            BoardColumn(
                board_id=board.id,
                name=column_def["name"],
                color=column_def["color"],
                position=position,
            )
        )
    session.commit()

    log_activity(
        session, "board", board.id, "created",
        {"name": board.name, "workspace_id": board.workspace_id},
    )
    return board


@router.put("/{board_id}", response_model=BoardRead)
def update_board(board_id: str, payload: BoardUpdate, session: Session = Depends(get_session)):
    board = session.get(Board, board_id)
    if not board:
        raise HTTPException(status_code=404, detail="Board not found")

    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(board, field, value)

    session.add(board)
    session.commit()
    session.refresh(board)

    log_activity(session, "board", board.id, "updated", updates)
    return board


@router.delete("/{board_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_board(board_id: str, session: Session = Depends(get_session)):
    board = session.get(Board, board_id)
    if not board:
        raise HTTPException(status_code=404, detail="Board not found")

    delete_board_cascade(session, board_id)

    board_name = board.name
    session.delete(board)
    session.commit()

    log_activity(session, "board", board_id, "deleted", {"name": board_name})


# ---------------------------------------------------------------------------
# Columns
# ---------------------------------------------------------------------------
@router.get("/{board_id}/columns", response_model=List[BoardColumnRead])
def list_columns(board_id: str, session: Session = Depends(get_session)):
    board = session.get(Board, board_id)
    if not board:
        raise HTTPException(status_code=404, detail="Board not found")

    statement = (
        select(BoardColumn)
        .where(BoardColumn.board_id == board_id)
        .order_by(BoardColumn.position)
    )
    return session.exec(statement).all()


@router.post("/{board_id}/columns", response_model=BoardColumnRead, status_code=status.HTTP_201_CREATED)
def create_column(board_id: str, payload: BoardColumnCreate, session: Session = Depends(get_session)):
    board = session.get(Board, board_id)
    if not board:
        raise HTTPException(status_code=404, detail="Board not found")

    column = BoardColumn(board_id=board_id, **payload.model_dump())
    session.add(column)
    session.commit()
    session.refresh(column)
    return column


@router.put("/{board_id}/columns/{column_id}", response_model=BoardColumnRead)
def update_column(
    board_id: str,
    column_id: str,
    payload: BoardColumnUpdate,
    session: Session = Depends(get_session),
):
    column = session.get(BoardColumn, column_id)
    if not column or column.board_id != board_id:
        raise HTTPException(status_code=404, detail="Column not found")

    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(column, field, value)

    session.add(column)
    session.commit()
    session.refresh(column)
    return column


@router.delete("/{board_id}/columns/{column_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_column(board_id: str, column_id: str, session: Session = Depends(get_session)):
    column = session.get(BoardColumn, column_id)
    if not column or column.board_id != board_id:
        raise HTTPException(status_code=404, detail="Column not found")

    delete_column_cascade(session, column_id)
    session.delete(column)
    session.commit()
