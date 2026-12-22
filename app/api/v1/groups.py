from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.session import get_db
from app.models.group import Group, GroupMember
from app.models.user import User
from app.schemas.group import (
    GroupCreateRequest,
    GroupDetailOut,
    GroupJoinRequest,
    GroupLocationUpdate,
    GroupMemberOut,
    GroupSummaryOut,
)

router = APIRouter(prefix="/groups", tags=["groups"])


def _qr_payload(join_token: str) -> str:
    return f"shikhara://join?token={join_token}"


def _build_group_detail(group: Group, db: Session) -> GroupDetailOut:
    rows = db.execute(
        select(GroupMember, User.phone, User.display_name)
        .join(User, User.id == GroupMember.user_id)
        .where(GroupMember.group_id == group.id)
        .order_by(GroupMember.joined_at.asc())
    ).all()
    members = [
        GroupMemberOut(
            user_id=m.user_id,
            phone=phone,
            display_name=display_name,
            role=m.role,
            joined_at=m.joined_at,
            last_lat=m.last_lat,
            last_lon=m.last_lon,
            last_seen=m.last_seen,
        )
        for m, phone, display_name in rows
    ]
    return GroupDetailOut(
        id=group.id,
        name=group.name,
        owner_id=group.owner_id,
        trip_id=group.trip_id,
        join_code=group.join_code,
        join_token=group.join_token,
        qr_payload=_qr_payload(group.join_token),
        is_active=group.is_active,
        created_at=group.created_at,
        members=members,
    )


def _require_membership(group_id: UUID, user: User, db: Session) -> tuple[Group, GroupMember]:
    group = db.get(Group, group_id)
    if group is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Group not found")
    member = db.execute(
        select(GroupMember).where(
            GroupMember.group_id == group_id,
            GroupMember.user_id == user.id,
        )
    ).scalar_one_or_none()
    if member is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this group",
        )
    return group, member


@router.post("", response_model=GroupDetailOut, status_code=status.HTTP_201_CREATED)
def create_group(
    body: GroupCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GroupDetailOut:
    group = Group(
        name=body.name.strip(),
        owner_id=current_user.id,
        trip_id=body.trip_id,
    )
    db.add(group)
    db.flush()
    db.add(GroupMember(group_id=group.id, user_id=current_user.id, role="leader"))
    db.commit()
    db.refresh(group)
    return _build_group_detail(group, db)


@router.get("", response_model=list[GroupSummaryOut])
def list_my_groups(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[GroupSummaryOut]:
    rows = db.execute(
        select(Group, GroupMember.role)
        .join(GroupMember, GroupMember.group_id == Group.id)
        .where(GroupMember.user_id == current_user.id, Group.is_active.is_(True))
        .order_by(Group.created_at.desc())
    ).all()

    out: list[GroupSummaryOut] = []
    for group, role in rows:
        count = db.execute(
            select(func.count(GroupMember.id)).where(GroupMember.group_id == group.id)
        ).scalar_one()
        out.append(
            GroupSummaryOut(
                id=group.id,
                name=group.name,
                owner_id=group.owner_id,
                trip_id=group.trip_id,
                join_code=group.join_code,
                qr_payload=_qr_payload(group.join_token),
                role=role,
                member_count=int(count),
                created_at=group.created_at,
            )
        )
    return out


@router.post("/join", response_model=GroupDetailOut)
def join_group(
    body: GroupJoinRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GroupDetailOut:
    token = body.join_token.strip() if body.join_token else None
    code = body.join_code.strip().upper() if body.join_code else None
    if not token and not code:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Provide either join_token (from QR) or join_code",
        )

    stmt = select(Group).where(Group.is_active.is_(True))
    stmt = stmt.where(Group.join_token == token) if token else stmt.where(Group.join_code == code)
    group = db.execute(stmt).scalar_one_or_none()
    if group is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invalid or inactive group join token/code",
        )

    existing = db.execute(
        select(GroupMember).where(
            GroupMember.group_id == group.id,
            GroupMember.user_id == current_user.id,
        )
    ).scalar_one_or_none()
    if existing is None:
        db.add(GroupMember(group_id=group.id, user_id=current_user.id, role="member"))
        db.commit()

    return _build_group_detail(group, db)


@router.get("/{group_id}", response_model=GroupDetailOut)
def get_group(
    group_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GroupDetailOut:
    group, _ = _require_membership(group_id, current_user, db)
    return _build_group_detail(group, db)


@router.post("/{group_id}/location", response_model=GroupDetailOut)
def update_member_location(
    group_id: UUID,
    body: GroupLocationUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GroupDetailOut:
    group, member = _require_membership(group_id, current_user, db)
    seen = body.recorded_at or datetime.now(timezone.utc)
    if seen.tzinfo is None:
        seen = seen.replace(tzinfo=timezone.utc)
    member.last_lat = body.lat
    member.last_lon = body.lon
    member.last_seen = seen.astimezone(timezone.utc)
    db.add(member)
    db.commit()
    return _build_group_detail(group, db)


@router.post("/{group_id}/leave")
def leave_group(
    group_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    group, member = _require_membership(group_id, current_user, db)
    if group.owner_id == current_user.id:
        group.is_active = False
        db.add(group)
    db.delete(member)
    db.commit()
    return {"status": "left", "group_id": str(group_id)}
