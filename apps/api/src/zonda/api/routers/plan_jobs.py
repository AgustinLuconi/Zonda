"""Cálculo de planes en segundo plano: el panel deja el pedido y consulta cuándo termina."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from zonda.api.auth import CurrentUser, Staff
from zonda.api.schemas import PlanJobIn, PlanJobOut
from zonda.config import Settings, get_settings, today
from zonda.infrastructure.db.jobs import enqueue
from zonda.infrastructure.db.models import JobKind, JobStatus, PlanJobRow
from zonda.infrastructure.db.plan_service import PlanError, check_can_build, draft_for_update
from zonda.infrastructure.db.session import get_session

router = APIRouter(prefix="/plan-jobs", tags=["planificación"], dependencies=[Staff])
DB = Annotated[Session, Depends(get_session)]


def _out(job: PlanJobRow) -> PlanJobOut:
    return PlanJobOut(
        id=job.id,
        kind=job.kind.value,
        status=job.status.value,
        plan_id=job.plan_id,
        error=job.error,
        created_at=job.created_at,
        started_at=job.started_at,
        finished_at=job.finished_at,
    )


@router.post("", response_model=PlanJobOut, status_code=status.HTTP_202_ACCEPTED)
def create_job(
    body: PlanJobIn,
    session: DB,
    user: CurrentUser,
    settings: Annotated[Settings, Depends(get_settings)],
) -> PlanJobOut:
    """Deja el cálculo en la cola. La flota, los envíos o el borrador se revisan antes."""
    try:
        if body.kind == "reoptimize":
            assert body.plan_id is not None
            draft_for_update(session, body.plan_id)
            # Si ya hay un cálculo pendiente para ese borrador, se devuelve ese y no se duplica.
            pending = session.scalars(
                select(PlanJobRow).where(
                    PlanJobRow.kind == JobKind.REOPTIMIZE,
                    PlanJobRow.status.in_([JobStatus.QUEUED, JobStatus.RUNNING]),
                    PlanJobRow.params["plan_id"].astext == str(body.plan_id),
                )
            ).first()
            if pending is not None:
                session.rollback()
                return _out(pending)
            params: dict[str, object] = {"plan_id": str(body.plan_id)}
            kind = JobKind.REOPTIMIZE
        else:
            check_can_build(session, body.vehicle_ids, body.shipment_ids)
            params = {
                "service_date": (body.service_date or today(settings)).isoformat(),
                "name": body.name,
                "vehicle_ids": [str(v) for v in body.vehicle_ids] if body.vehicle_ids else None,
                "shipment_ids": [str(s) for s in body.shipment_ids] if body.shipment_ids else None,
            }
            kind = JobKind.CREATE
    except PlanError as exc:
        raise HTTPException(exc.status, exc.message) from exc

    job = enqueue(session, kind, params, uuid.UUID(user.id))
    session.commit()
    session.refresh(job)
    return _out(job)


@router.get("/{job_id}", response_model=PlanJobOut)
def get_job(job_id: uuid.UUID, session: DB) -> PlanJobOut:
    job = session.get(PlanJobRow, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No existe ese cálculo")
    return _out(job)
