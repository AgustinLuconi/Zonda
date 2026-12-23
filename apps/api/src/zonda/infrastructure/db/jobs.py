"""Cola de trabajos de planificación sobre PostgreSQL.

No hace falta Redis: cada trabajo es una fila de plan_jobs. El proceso de segundo plano toma
el más viejo con SELECT ... FOR UPDATE SKIP LOCKED, así varios procesos pueden trabajar a la vez
sin agarrar el mismo. Si un proceso se corta a mitad de un cálculo, el trabajo queda "running";
al arrancar, el proceso marca como fallidos los que llevan demasiado tiempo así.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from zonda.application.planning import PlanRoutes
from zonda.domain.ports import RouteGeometryProvider, RoutingError
from zonda.infrastructure.db.models import JobKind, JobStatus, PlanJobRow
from zonda.infrastructure.db.plan_service import PlanError, build_plan, reoptimize_plan

logger = logging.getLogger(__name__)

SessionFactory = Callable[[], Session]


def enqueue(
    session: Session,
    kind: JobKind,
    params: dict[str, object],
    created_by_id: uuid.UUID | None,
) -> PlanJobRow:
    job = PlanJobRow(kind=kind, params=params, created_by_id=created_by_id)
    session.add(job)
    session.flush()
    return job


def claim_next(session: Session) -> PlanJobRow | None:
    """Toma el trabajo en cola más viejo y lo marca "running". Hace commit."""
    job = session.scalars(
        select(PlanJobRow)
        .where(PlanJobRow.status == JobStatus.QUEUED)
        .order_by(PlanJobRow.created_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    ).first()
    if job is None:
        session.rollback()
        return None
    job.status = JobStatus.RUNNING
    job.started_at = datetime.now(UTC)
    session.commit()
    return job


def _execute(
    session: Session, job: PlanJobRow, planner: PlanRoutes, geometry: RouteGeometryProvider
) -> uuid.UUID:
    params = job.params
    if job.kind is JobKind.REOPTIMIZE:
        return reoptimize_plan(session, planner, geometry, uuid.UUID(str(params["plan_id"])))

    def ids(key: str) -> list[uuid.UUID] | None:
        value = params.get(key)
        return [uuid.UUID(str(v)) for v in value] if isinstance(value, list) else None

    return build_plan(
        session,
        planner,
        geometry,
        vehicle_ids=ids("vehicle_ids"),
        shipment_ids=ids("shipment_ids"),
        service_date=date.fromisoformat(str(params["service_date"])),
        name=str(params["name"]) if params.get("name") else None,
        created_by_id=job.created_by_id,
    )


def run_job(
    factory: SessionFactory,
    job_id: uuid.UUID,
    planner: PlanRoutes,
    geometry: RouteGeometryProvider,
) -> JobStatus:
    """Calcula un trabajo ya tomado y guarda el resultado o el error."""
    error: str | None = None
    plan_id: uuid.UUID | None = None
    with factory() as session:
        job = session.get(PlanJobRow, job_id)
        if job is None:
            return JobStatus.FAILED
        try:
            plan_id = _execute(session, job, planner, geometry)
            session.commit()
        except PlanError as exc:
            session.rollback()
            error = exc.message
        except RoutingError as exc:
            session.rollback()
            error = f"No se pudo calcular el plan: {exc}"
        except Exception:
            session.rollback()
            logger.exception("Falló el trabajo de planificación %s", job_id)
            error = "Error inesperado al calcular el plan. Probá de nuevo."

    with factory() as session:
        session.execute(
            update(PlanJobRow)
            .where(PlanJobRow.id == job_id)
            .values(
                status=JobStatus.FAILED if error else JobStatus.DONE,
                error=error[:500] if error else None,
                plan_id=plan_id,
                finished_at=datetime.now(UTC),
            )
        )
        session.commit()
    return JobStatus.FAILED if error else JobStatus.DONE


def run_pending(
    factory: SessionFactory, planner: PlanRoutes, geometry: RouteGeometryProvider
) -> int:
    """Calcula todos los trabajos en cola, uno por uno. Devuelve cuántos hizo."""
    done = 0
    while True:
        with factory() as session:
            job = claim_next(session)
            job_id = job.id if job else None
        if job_id is None:
            return done
        run_job(factory, job_id, planner, geometry)
        done += 1


def fail_stale(factory: SessionFactory, older_than: timedelta) -> int:
    """Marca como fallidos los trabajos que quedaron "running" de un proceso que se cortó."""
    limit = datetime.now(UTC) - older_than
    with factory() as session:
        stale = session.scalars(
            select(PlanJobRow)
            .where(PlanJobRow.status == JobStatus.RUNNING, PlanJobRow.started_at < limit)
            .with_for_update(skip_locked=True)
        ).all()
        for job in stale:
            job.status = JobStatus.FAILED
            job.error = "El cálculo se interrumpió. Probá de nuevo."
            job.finished_at = datetime.now(UTC)
        session.commit()
        return len(stale)
