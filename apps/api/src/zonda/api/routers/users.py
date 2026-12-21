"""Gestión de usuarios (solo administradores)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from zonda.api.auth import AdminOnly, CurrentUser, user_from_row
from zonda.api.schemas import UserCreate, UserOut, UserUpdate
from zonda.domain.users import Role
from zonda.infrastructure.db.models import UserRow
from zonda.infrastructure.db.session import get_session
from zonda.infrastructure.security import hash_password

router = APIRouter(prefix="/users", tags=["usuarios"], dependencies=[AdminOnly])
DB = Annotated[Session, Depends(get_session)]


def _out(row: UserRow) -> UserOut:
    return UserOut.from_user(user_from_row(row), is_active=row.is_active)


@router.get("", response_model=list[UserOut])
def list_users(session: DB) -> list[UserOut]:
    return [_out(r) for r in session.scalars(select(UserRow).order_by(UserRow.full_name))]


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(body: UserCreate, session: DB) -> UserOut:
    row = UserRow(
        email=body.email,
        full_name=body.full_name,
        password_hash=hash_password(body.password),
        role=body.role,
        is_active=True,
    )
    session.add(row)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Ya existe un usuario con ese email") from exc
    session.refresh(row)
    return _out(row)


@router.patch("/{user_id}", response_model=UserOut)
def update_user(user_id: uuid.UUID, body: UserUpdate, session: DB, me: CurrentUser) -> UserOut:
    row = session.get(UserRow, user_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Usuario no encontrado")

    # Un admin no puede sacarse el rol ni desactivarse a sí mismo: evita quedar sin acceso.
    if str(row.id) == me.id and (
        (body.role is not None and body.role != Role.ADMIN) or body.is_active is False
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "No podés quitarte el rol de administrador ni desactivarte"
        )

    if body.full_name is not None:
        row.full_name = body.full_name
    if body.role is not None:
        row.role = body.role
    if body.is_active is not None:
        row.is_active = body.is_active
    if body.password is not None:
        row.password_hash = hash_password(body.password)
    session.commit()
    session.refresh(row)
    return _out(row)
