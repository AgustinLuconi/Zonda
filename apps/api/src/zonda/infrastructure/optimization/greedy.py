"""Optimizador simple por vecino más cercano.

No busca el óptimo: está para desarrollar y probar sin levantar VROOM. Respeta capacidad,
habilidades, ventanas horarias y la jornada del vehículo, pero elige siempre la parada
posible más cercana en tiempo, así que en problemas reales da rutas peores que VROOM.
"""

from __future__ import annotations

from zonda.domain.indexing import depot_index, shipment_index
from zonda.domain.models import (
    Plan,
    PlannedRoute,
    PlannedStop,
    RoutingProblem,
    Shipment,
    TravelMatrix,
    Vehicle,
)


class GreedyOptimizer:
    name = "greedy"

    def optimize(self, problem: RoutingProblem, matrix: TravelMatrix) -> Plan:
        pending = set(range(len(problem.shipments)))
        routes: list[PlannedRoute] = []

        for vehicle in problem.vehicles:
            route = self._build_route(problem, matrix, vehicle, pending)
            if route is not None:
                routes.append(route)

        unassigned = tuple(problem.shipments[i].id for i in sorted(pending))
        return Plan(routes=tuple(routes), unassigned=unassigned, engine=self.name)

    def _build_route(
        self,
        problem: RoutingProblem,
        matrix: TravelMatrix,
        vehicle: Vehicle,
        pending: set[int],
    ) -> PlannedRoute | None:
        home = depot_index(problem, vehicle.depot_id)
        position = home
        clock = vehicle.shift.start
        load = 0.0
        distance = 0
        visits: list[tuple[int, int]] = []  # (posición del envío, hora de llegada)

        while True:
            best: tuple[int, int, int] | None = None  # (llegada, posición, salida)
            for pos in pending:
                shipment = problem.shipments[pos]
                if not self._fits(vehicle, shipment, load):
                    continue
                idx = shipment_index(problem, pos)
                arrival = clock + matrix.durations[position][idx]
                start_service = arrival
                if shipment.time_window is not None:
                    if arrival > shipment.time_window.end:
                        continue
                    start_service = max(arrival, shipment.time_window.start)
                departure = start_service + shipment.service_seconds
                if departure + matrix.durations[idx][home] > vehicle.shift.end:
                    continue
                if best is None or (arrival, pos) < (best[0], best[1]):
                    best = (arrival, pos, departure)

            if best is None:
                break
            arrival, pos, departure = best
            idx = shipment_index(problem, pos)
            distance += matrix.distances[position][idx]
            load += problem.shipments[pos].weight_kg
            visits.append((pos, arrival))
            pending.discard(pos)
            position = idx
            clock = departure

        if not visits:
            return None

        distance += matrix.distances[position][home]
        end = clock + matrix.durations[position][home]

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

        return PlannedRoute(
            vehicle_id=vehicle.id,
            stops=tuple(stops),
            distance_m=distance,
            duration_s=end - vehicle.shift.start,
            start_seconds=vehicle.shift.start,
            end_seconds=end,
            load_kg=round(load, 3),
        )

    @staticmethod
    def _fits(vehicle: Vehicle, shipment: Shipment, load: float) -> bool:
        if load + shipment.weight_kg > vehicle.capacity_kg:
            return False
        return shipment.required_skills <= vehicle.skills
