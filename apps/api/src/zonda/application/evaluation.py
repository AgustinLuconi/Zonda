"""Calcular horarios, cargas y distancias de rutas cuyo orden ya está decidido.

Lo usa el ajuste manual de un plan: el despachante mueve paradas y acá se recalcula todo
sin volver a optimizar. Las reglas de tiempo son las mismas que las del optimizador simple:
si se llega antes de la ventana horaria se espera, y no se descarta nada aunque se llegue
tarde o se pase de capacidad (eso lo marca la API como aviso).
"""

from __future__ import annotations

from collections.abc import Sequence

from zonda.domain.indexing import depot_index, shipment_index
from zonda.domain.models import Plan, PlannedRoute, PlannedStop, RoutingProblem, TravelMatrix

Assignment = Sequence[tuple[str, Sequence[str]]]
"""Pares (id del vehículo, ids de los envíos en el orden en que se visitan)."""


def evaluate_routes(
    problem: RoutingProblem, matrix: TravelMatrix, assignment: Assignment, engine: str
) -> Plan:
    positions = {s.id: i for i, s in enumerate(problem.shipments)}
    vehicles = {v.id: v for v in problem.vehicles}
    used: set[str] = set()
    routes: list[PlannedRoute] = []

    for vehicle_id, shipment_ids in assignment:
        if not shipment_ids:
            continue
        vehicle = vehicles[vehicle_id]
        home = depot_index(problem, vehicle.depot_id)
        position = home
        clock = vehicle.shift.start
        distance = 0
        visits: list[tuple[int, int]] = []
        for shipment_id in shipment_ids:
            pos = positions[shipment_id]
            shipment = problem.shipments[pos]
            idx = shipment_index(problem, pos)
            arrival = clock + matrix.durations[position][idx]
            start_service = arrival
            if shipment.time_window is not None:
                start_service = max(arrival, shipment.time_window.start)
            distance += matrix.distances[position][idx]
            visits.append((pos, arrival))
            clock = start_service + shipment.service_seconds
            position = idx
            used.add(shipment_id)

        distance += matrix.distances[position][home]
        end = clock + matrix.durations[position][home]
        load = sum(problem.shipments[pos].weight_kg for pos, _ in visits)
        remaining = load
        stops: list[PlannedStop] = []
        for pos, arrival in visits:
            shipment = problem.shipments[pos]
            remaining -= shipment.weight_kg
            stops.append(
                PlannedStop(
                    shipment_id=shipment.id,
                    location=shipment.location,
                    arrival_seconds=arrival,
                    load_after_kg=round(remaining, 3),
                )
            )
        routes.append(
            PlannedRoute(
                vehicle_id=vehicle.id,
                stops=tuple(stops),
                distance_m=distance,
                duration_s=end - vehicle.shift.start,
                start_seconds=vehicle.shift.start,
                end_seconds=end,
                load_kg=round(load, 3),
            )
        )

    unassigned = tuple(s.id for s in problem.shipments if s.id not in used)
    return Plan(routes=tuple(routes), unassigned=unassigned, engine=engine)
