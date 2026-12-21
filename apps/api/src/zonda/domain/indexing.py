"""Convención de índices de la matriz de viaje.

Los depósitos van primero (en el orden de ``problem.depots``) y después los envíos
(en el orden de ``problem.shipments``). Todos los adaptadores usan esta misma convención.
"""

from __future__ import annotations

from zonda.domain.models import Location, RoutingProblem


def problem_locations(problem: RoutingProblem) -> list[Location]:
    return [d.location for d in problem.depots] + [s.location for s in problem.shipments]


def depot_index(problem: RoutingProblem, depot_id: str) -> int:
    for i, depot in enumerate(problem.depots):
        if depot.id == depot_id:
            return i
    raise KeyError(depot_id)


def shipment_index(problem: RoutingProblem, position: int) -> int:
    """Índice en la matriz del envío que está en la posición ``position`` de la lista."""
    return len(problem.depots) + position
