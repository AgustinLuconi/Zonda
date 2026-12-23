"""Proceso de segundo plano: calcula los planes que el panel deja en la cola.

uv run zonda worker            # se queda escuchando
uv run zonda worker --once     # calcula lo que haya y termina
"""

from __future__ import annotations

import logging
import time
from datetime import timedelta

from zonda.api.deps import build_geometry_provider, build_matrix_provider, build_optimizer
from zonda.application.planning import PlanRoutes
from zonda.config import get_settings
from zonda.infrastructure.db.jobs import fail_stale, run_pending
from zonda.infrastructure.db.session import get_sessionmaker

logger = logging.getLogger("zonda.worker")

STALE_AFTER = timedelta(minutes=15)


def run_worker(once: bool = False, poll_seconds: float = 1.0) -> None:
    settings = get_settings()
    planner = PlanRoutes(build_matrix_provider(settings), build_optimizer(settings))
    geometry = build_geometry_provider(settings)
    factory = get_sessionmaker()

    stale = fail_stale(factory, STALE_AFTER)
    if stale:
        logger.warning("Marqué %s trabajo(s) interrumpidos como fallidos", stale)
    logger.info(
        "Proceso de planificación listo (tiempos: %s, optimizador: %s, mapa: %s)",
        settings.matrix_provider,
        settings.optimizer,
        geometry.name,
    )

    while True:
        done = run_pending(factory, planner, geometry)
        if done:
            logger.info("Calculé %s plan(es)", done)
        if once:
            return
        time.sleep(poll_seconds)
