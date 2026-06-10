"""SQLModel table definitions and request/response schemas."""

from datetime import date, datetime
from enum import Enum
from typing import List, Optional
from uuid import uuid4

from sqlalchemy import Column, JSON
from sqlmodel import Field, SQLModel


# ---------------------------------------------------------------------------
# Workspaces
# ---------------------------------------------------------------------------
class WorkspaceBase(SQLModel):
    name: str
    description: Optional[str] = None
    color: str = "#6366f1"


class Workspace(WorkspaceBase, table=True):
    __tablename__ = "workspaces"

    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)


class WorkspaceCreate(WorkspaceBase):
    pass


class WorkspaceUpdate(SQLModel):
    name: Optional[str] = None
    description: Optional[str] = None
    color: Optional[str] = None


class WorkspaceRead(WorkspaceBase):
    id: str
    created_at: datetime


# ---------------------------------------------------------------------------
# Boards
# ---------------------------------------------------------------------------
class BoardBase(SQLModel):
    workspace_id: str = Field(foreign_key="workspaces.id", index=True)
    name: str
    description: Optional[str] = None


class Board(BoardBase, table=True):
    __tablename__ = "boards"

    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)


class BoardCreate(BoardBase):
    pass


class BoardUpdate(SQLModel):
    name: Optional[str] = None
    description: Optional[str] = None


class BoardRead(BoardBase):
    id: str
    created_at: datetime


# ---------------------------------------------------------------------------
# Columns (status columns on a board)
# ---------------------------------------------------------------------------
class BoardColumnBase(SQLModel):
    board_id: str = Field(foreign_key="boards.id", index=True)
    name: str
    color: str = "#6366f1"
    position: int


class BoardColumn(BoardColumnBase, table=True):
    __tablename__ = "columns"

    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)


class BoardColumnCreate(SQLModel):
    name: str
    color: str = "#6366f1"
    position: int


class BoardColumnUpdate(SQLModel):
    name: Optional[str] = None
    color: Optional[str] = None
    position: Optional[int] = None


class BoardColumnRead(BoardColumnBase):
    id: str


def is_done_column(column_name: str) -> bool:
    """Heuristic: a column represents the 'completed' state if it's named 'Done'."""
    return column_name.strip().lower() == "done"


# ---------------------------------------------------------------------------
# Tasks
# ---------------------------------------------------------------------------
class Priority(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"


class TaskBase(SQLModel):
    board_id: str = Field(foreign_key="boards.id", index=True)
    column_id: str = Field(foreign_key="columns.id", index=True)
    title: str
    description: Optional[str] = None
    assignee: Optional[str] = None
    priority: Priority = Priority.medium
    deadline: Optional[date] = None
    position: int


class Task(TaskBase, table=True):
    __tablename__ = "tasks"

    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    tags: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class TaskCreate(SQLModel):
    board_id: str
    column_id: str
    title: str
    description: Optional[str] = None
    assignee: Optional[str] = None
    priority: Priority = Priority.medium
    deadline: Optional[date] = None
    tags: List[str] = Field(default_factory=list)


class TaskUpdate(SQLModel):
    title: Optional[str] = None
    description: Optional[str] = None
    assignee: Optional[str] = None
    priority: Optional[Priority] = None
    deadline: Optional[date] = None
    tags: Optional[List[str]] = None


class TaskMove(SQLModel):
    column_id: str
    position: int


class TaskRead(TaskBase):
    id: str
    tags: List[str]
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# Members
# ---------------------------------------------------------------------------
class MemberBase(SQLModel):
    name: str
    email: Optional[str] = Field(default=None, unique=True, index=True)
    avatar_color: str = "#6366f1"


class Member(MemberBase, table=True):
    __tablename__ = "members"

    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)


class MemberCreate(MemberBase):
    pass


class MemberUpdate(SQLModel):
    name: Optional[str] = None
    email: Optional[str] = None
    avatar_color: Optional[str] = None


class MemberRead(MemberBase):
    id: str
    created_at: datetime


# ---------------------------------------------------------------------------
# Comments
# ---------------------------------------------------------------------------
class CommentBase(SQLModel):
    task_id: str = Field(foreign_key="tasks.id", index=True)
    author: str
    content: str


class Comment(CommentBase, table=True):
    __tablename__ = "comments"

    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)


class CommentCreate(SQLModel):
    author: str
    content: str


class CommentRead(CommentBase):
    id: str
    created_at: datetime


# ---------------------------------------------------------------------------
# Activity Log
# ---------------------------------------------------------------------------
class ActivityLogBase(SQLModel):
    entity_type: str
    entity_id: str
    action: str


class ActivityLog(ActivityLogBase, table=True):
    __tablename__ = "activity_log"

    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    details: Optional[dict] = Field(default=None, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=datetime.utcnow)


class ActivityLogCreate(ActivityLogBase):
    details: Optional[dict] = None


class ActivityLogRead(ActivityLogBase):
    id: str
    details: Optional[dict] = None
    created_at: datetime
