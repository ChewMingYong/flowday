"""Team member management endpoints."""

from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session, select

from database import get_session, log_activity
from models import Member, MemberCreate, MemberRead, MemberUpdate

router = APIRouter(prefix="/members", tags=["members"])


@router.get("", response_model=List[MemberRead])
def list_members(session: Session = Depends(get_session)):
    return session.exec(select(Member)).all()


@router.post("", response_model=MemberRead, status_code=status.HTTP_201_CREATED)
def create_member(payload: MemberCreate, session: Session = Depends(get_session)):
    member = Member.model_validate(payload)
    session.add(member)
    session.commit()
    session.refresh(member)

    log_activity(session, "member", member.id, "created", {"name": member.name})
    return member


@router.put("/{member_id}", response_model=MemberRead)
def update_member(member_id: str, payload: MemberUpdate, session: Session = Depends(get_session)):
    member = session.get(Member, member_id)
    if not member:
        raise HTTPException(status_code=404, detail="Member not found")

    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(member, field, value)

    session.add(member)
    session.commit()
    session.refresh(member)

    log_activity(session, "member", member.id, "updated", updates)
    return member


@router.delete("/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_member(member_id: str, session: Session = Depends(get_session)):
    member = session.get(Member, member_id)
    if not member:
        raise HTTPException(status_code=404, detail="Member not found")

    member_name = member.name
    session.delete(member)
    session.commit()

    log_activity(session, "member", member_id, "deleted", {"name": member_name})
