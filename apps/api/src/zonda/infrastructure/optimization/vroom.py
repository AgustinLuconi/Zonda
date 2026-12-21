"""Adaptador para VROOM (vroom-express), con la matriz de viaje calculada por Zonda.

VROOM trabaja con ids y cantidades enteras, así que los pesos se mandan en gramos y los ids y
habilidades se traducen a enteros. Ver https://github.com/VROOM-Project/vroom/blob/master/docs/API.md
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx

from zonda.domain.indexing import depot_index, shipment_index
from zonda.domain.models import Plan, PlannedRoute, PlannedStop, RoutingProblem, TravelMatrix
from zonda.domain.ports import RoutingError

PROFILE = "car"


def _grams(kg: float) -> int:
    return round(kg * 1000)


@dataclass(frozen=True, slots=True)
class VroomRequest:
    payload: dict[str, Any]
    vehicle_ids: dict[int, str]
    job_positions: dict[int, int]


def build_request(problem: RoutingProblem, matrix: TravelMatrix) -> VroomRequest:
    skill_codes: dict[str, int] = {}

    def skills(names: frozenset[str]) -> list[int]:
        return sorted(skill_codes.setdefault(n, len(skill_codes) + 1) for n in sorted(names))

    vehicles = []
    vehicle_ids: dict[int, str] = {}
    for number, vehicle in enumerate(problem.vehicles, start=1):
        home = depot_index(problem, vehicle.depot_id)
        vehicle_ids[number] = vehicle.id
        item: dict[str, Any] = {
            "id": number,
            "description": vehicle.id,
            "profile": PROFILE,
            "start_index": home,
            "end_index": home,
            "capacity": [_grams(vehicle.capacity_kg)],
            "time_window": [vehicle.shift.start, vehicle.shift.end],
        }
        if vehicle.skills:
            item["skills"] = skills(vehicle.skills)
        vehicles.append(item)

    jobs = []
    job_positions: dict[int, int] = {}
    for pos, shipment in enumerate(problem.shipments):
        number = pos + 1
        job_positions[number] = pos
        job: dict[str, Any] = {
            "id": number,
            "description": shipment.id,
            "location_index": shipment_index(problem, pos),
            "service": shipment.service_seconds,
            "delivery": [_grams(shipment.weight_kg)],
            "priority": shipment.priority,
        }
        if shipment.time_window is not None:
            job["time_windows"] = [[shipment.time_window.start, shipment.time_window.end]]
        if shipment.required_skills:
            job["skills"] = skills(shipment.required_skills)
        jobs.append(job)

    # Si un envío pide una habilidad que ningún vehículo tiene, VROOM lo deja sin asignar.
    payload = {
        "vehicles": vehicles,
        "jobs": jobs,
        "matrices": {
            PROFILE: {
                "durations": [list(row) for row in matrix.durations],
                "distances": [list(row) for row in matrix.distances],
            }
        },
    }
    return VroomRequest(payload=payload, vehicle_ids=vehicle_ids, job_positions=job_positions)


def _route_distance(
    problem: RoutingProblem, matrix: TravelMatrix, vehicle_id: str, positions: list[int]
) -> int:
    """Distancia recorrida según nuestra matriz: VROOM no siempre la devuelve."""
    vehicle = next(v for v in problem.vehicles if v.id == vehicle_id)
    home = depot_index(problem, vehicle.depot_id)
    path = [home, *(shipment_index(problem, p) for p in positions), home]
    return sum(matrix.distances[a][b] for a, b in zip(path, path[1:], strict=False))


def parse_response(
    problem: RoutingProblem,
    matrix: TravelMatrix,
    request: VroomRequest,
    body: dict[str, Any],
    engine: str = "vroom",
) -> Plan:
    if body.get("code") != 0:
        raise RoutingError(f"VROOM respondió con error {body.get('code')}: {body.get('error')}")

    routes: list[PlannedRoute] = []
    for raw in body.get("routes", []):
        steps = raw.get("steps", [])
        stops = []
        positions: list[int] = []
        start = end = 0
        load = 0.0
        for step in steps:
            kind = step.get("type")
            if kind == "start":
                start = int(step["arrival"])
                load = step.get("load", [0])[0] / 1000
            elif kind == "end":
                end = int(step["arrival"])
            elif kind == "job":
                position = request.job_positions[int(step["id"])]
                positions.append(position)
                shipment = problem.shipments[position]
                stops.append(
                    PlannedStop(
                        shipment_id=shipment.id,
                        location=shipment.location,
                        arrival_seconds=int(step["arrival"]),
                        load_after_kg=step.get("load", [0])[0] / 1000,
                    )
                )
        vehicle_id = request.vehicle_ids[int(raw["vehicle"])]
        routes.append(
            PlannedRoute(
                vehicle_id=vehicle_id,
                stops=tuple(stops),
                distance_m=_route_distance(problem, matrix, vehicle_id, positions),
                duration_s=end - start,
                start_seconds=start,
                end_seconds=end,
                load_kg=load,
            )
        )

    unassigned = tuple(
        problem.shipments[request.job_positions[int(item["id"])]].id
        for item in body.get("unassigned", [])
    )
    return Plan(routes=tuple(routes), unassigned=unassigned, engine=engine)


class VroomOptimizer:
    name = "vroom"

    def __init__(self, base_url: str, timeout_s: float = 60.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_s

    def optimize(self, problem: RoutingProblem, matrix: TravelMatrix) -> Plan:
        request = build_request(problem, matrix)
        try:
            response = httpx.post(f"{self._base_url}/", json=request.payload, timeout=self._timeout)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise RoutingError(f"No se pudo consultar VROOM: {exc}") from exc
        return parse_response(problem, matrix, request, response.json(), engine=self.name)
