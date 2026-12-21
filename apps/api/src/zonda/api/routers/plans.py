from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from zonda.api.auth import Staff
from zonda.api.deps import get_planner
from zonda.api.schemas import PlanOut, PlanPreviewIn, PlanRequest
from zonda.application.planning import PlanRoutes
from zonda.infrastructure.db.repositories import load_problem
from zonda.infrastructure.db.session import get_session

router = APIRouter(prefix="/plans", tags=["planificación"], dependencies=[Staff])

Planner = Annotated[PlanRoutes, Depends(get_planner)]


@router.post("/preview", response_model=PlanOut)
def preview_plan(body: PlanPreviewIn, planner: Planner) -> PlanOut:
    """Planifica con los datos que vienen en el pedido, sin leer ni guardar en la base."""
    return PlanOut.from_domain(planner.execute(body.to_domain()))


@router.post("", response_model=PlanOut)
def plan_from_stored(
    body: PlanRequest,
    planner: Planner,
    session: Annotated[Session, Depends(get_session)],
) -> PlanOut:
    """Planifica con los vehículos y envíos guardados (por defecto, todos los pendientes)."""
    problem = load_problem(session, body.vehicle_ids, body.shipment_ids)
    return PlanOut.from_domain(planner.execute(problem))
