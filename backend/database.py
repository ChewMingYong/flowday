"""SQLite database connection, engine, and session management."""

from pathlib import Path

from fastapi.encoders import jsonable_encoder
from sqlalchemy import event, func
from sqlalchemy.engine import Engine
from sqlmodel import Session, SQLModel, create_engine, select

from config import settings

# Resolve DATABASE_URL relative to the project root (parent of backend/),
# so flowday.db is created in the same place regardless of the working
# directory the server is launched from.
ROOT_DIR = Path(__file__).resolve().parent.parent

_db_path = Path(settings.DATABASE_URL)
if not _db_path.is_absolute():
    _db_path = (ROOT_DIR / _db_path).resolve()

DATABASE_URL = f"sqlite:///{_db_path}"

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})


@event.listens_for(Engine, "connect")
def _enable_foreign_keys(dbapi_connection, connection_record):
    """Enforce FOREIGN KEY constraints on SQLite (off by default)."""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def init_db() -> None:
    """Create all tables defined on SQLModel models."""
    import models  # noqa: F401  (registers tables on SQLModel.metadata)

    SQLModel.metadata.create_all(engine)


def get_session():
    """FastAPI dependency that yields a database session."""
    with Session(engine) as session:
        yield session


def log_activity(
    session: Session,
    entity_type: str,
    entity_id: str,
    action: str,
    details: dict | None = None,
) -> None:
    """Record an entry in the activity log."""
    from models import ActivityLog

    session.add(
        ActivityLog(
            entity_type=entity_type,
            entity_id=entity_id,
            action=action,
            details=jsonable_encoder(details) if details is not None else None,
        )
    )
    session.commit()


def delete_board_cascade(session: Session, board_id: str) -> None:
    """Delete all comments, tasks, and columns belonging to a board (not the board itself)."""
    from models import BoardColumn, Comment, Task

    tasks = session.exec(select(Task).where(Task.board_id == board_id)).all()
    task_ids = [task.id for task in tasks]

    if task_ids:
        comments = session.exec(select(Comment).where(Comment.task_id.in_(task_ids))).all()
        for comment in comments:
            session.delete(comment)
        session.flush()

        for task in tasks:
            session.delete(task)
        session.flush()

    columns = session.exec(select(BoardColumn).where(BoardColumn.board_id == board_id)).all()
    for column in columns:
        session.delete(column)
    session.flush()


def next_position_in_column(session: Session, column_id: str) -> int:
    """Return the position a new task should take to be appended to a column."""
    from models import Task

    max_position = session.exec(
        select(func.max(Task.position)).where(Task.column_id == column_id)
    ).one()
    return (max_position + 1) if max_position is not None else 0


def delete_column_cascade(session: Session, column_id: str) -> None:
    """Delete all tasks (and their comments) belonging to a column (not the column itself)."""
    from models import Comment, Task

    tasks = session.exec(select(Task).where(Task.column_id == column_id)).all()
    task_ids = [task.id for task in tasks]

    if task_ids:
        comments = session.exec(select(Comment).where(Comment.task_id.in_(task_ids))).all()
        for comment in comments:
            session.delete(comment)
        session.flush()

        for task in tasks:
            session.delete(task)
        session.flush()
