"""Workspace CRUD endpoints."""

from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session, select

from database import delete_board_cascade, get_session, log_activity
from models import Board, Workspace, WorkspaceCreate, WorkspaceRead, WorkspaceUpdate

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


@router.get("", response_model=List[WorkspaceRead])
def list_workspaces(session: Session = Depends(get_session)):
    return session.exec(select(Workspace)).all()


@router.post("", response_model=WorkspaceRead, status_code=status.HTTP_201_CREATED)
def create_workspace(payload: WorkspaceCreate, session: Session = Depends(get_session)):
    workspace = Workspace.model_validate(payload)
    session.add(workspace)
    session.commit()
    session.refresh(workspace)

    log_activity(session, "workspace", workspace.id, "created", {"name": workspace.name})
    return workspace


@router.put("/{workspace_id}", response_model=WorkspaceRead)
def update_workspace(
    workspace_id: str, payload: WorkspaceUpdate, session: Session = Depends(get_session)
):
    workspace = session.get(Workspace, workspace_id)
    if not workspace:
        raise HTTPException(status_code=404, detail="Workspace not found")

    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(workspace, field, value)

    session.add(workspace)
    session.commit()
    session.refresh(workspace)

    log_activity(session, "workspace", workspace.id, "updated", updates)
    return workspace


@router.delete("/{workspace_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workspace(workspace_id: str, session: Session = Depends(get_session)):
    workspace = session.get(Workspace, workspace_id)
    if not workspace:
        raise HTTPException(status_code=404, detail="Workspace not found")

    boards = session.exec(select(Board).where(Board.workspace_id == workspace_id)).all()
    for board in boards:
        delete_board_cascade(session, board.id)
        session.delete(board)
    session.flush()

    workspace_name = workspace.name
    session.delete(workspace)
    session.commit()

    log_activity(session, "workspace", workspace_id, "deleted", {"name": workspace_name})
