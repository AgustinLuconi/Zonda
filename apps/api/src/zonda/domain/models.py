"""Entidades del dominio. No dependen de FastAPI, SQLAlchemy ni de ningún servicio externo."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class Location:
    """Un punto geográfico en grados decimales (WGS84)."""

    lat: float
    lon: float

    def __post_init__(self) -> None:
        if not -90 <= self.lat <= 90:
            raise ValueError(f"Latitud fuera de rango: {self.lat}")
        if not -180 <= self.lon <= 180:
            raise ValueError(f"Longitud fuera de rango: {self.lon}")


@dataclass(frozen=True, slots=True)
class TimeWindow:
    """Ventana horaria en segundos desde el inicio del día (00:00)."""

    start: int
    end: int

    def __post_init__(self) -> None:
        if self.start < 0 or self.end < self.start:
            raise ValueError(f"Ventana horaria inválida: {self.start}-{self.end}")


@dataclass(frozen=True, slots=True)
class Depot:
    id: str
    name: str
    location: Location


@dataclass(frozen=True, slots=True)
class Vehicle:
    id: str
    name: str
    depot_id: str
    capacity_kg: float
    shift: TimeWindow = field(default_factory=lambda: TimeWindow(8 * 3600, 18 * 3600))
    skills: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        if self.capacity_kg <= 0:
            raise ValueError("La capacidad del vehículo tiene que ser mayor a cero")


@dataclass(frozen=True, slots=True)
class Shipment:
    """Un envío a entregar en una parada."""

    id: str
    location: Location
    weight_kg: float
    service_seconds: int = 300
    time_window: TimeWindow | None = None
    required_skills: frozenset[str] = frozenset()
    priority: int = 0

    def __post_init__(self) -> None:
        if self.weight_kg < 0:
            raise ValueError("El peso del envío no puede ser negativo")
        if self.service_seconds < 0:
            raise ValueError("El tiempo de servicio no puede ser negativo")
        if not 0 <= self.priority <= 100:
            raise ValueError("La prioridad va de 0 a 100")


@dataclass(frozen=True, slots=True)
class RoutingProblem:
    """Todo lo que hace falta para planificar un día de reparto."""

    depots: tuple[Depot, ...]
    vehicles: tuple[Vehicle, ...]
    shipments: tuple[Shipment, ...]

    def __post_init__(self) -> None:
        depot_ids = {d.id for d in self.depots}
        for vehicle in self.vehicles:
            if vehicle.depot_id not in depot_ids:
                raise ValueError(f"El vehículo {vehicle.id} apunta a un depósito inexistente")
        shipment_ids = [s.id for s in self.shipments]
        if len(shipment_ids) != len(set(shipment_ids)):
            raise ValueError("Hay envíos con el mismo id")

    def depot(self, depot_id: str) -> Depot:
        for depot in self.depots:
            if depot.id == depot_id:
                return depot
        raise KeyError(depot_id)


@dataclass(frozen=True, slots=True)
class TravelMatrix:
    """Duraciones (segundos) y distancias (metros) entre cada par de puntos."""

    durations: tuple[tuple[int, ...], ...]
    distances: tuple[tuple[int, ...], ...]

    def __post_init__(self) -> None:
        size = len(self.durations)
        if len(self.distances) != size or any(
            len(row) != size for row in (*self.durations, *self.distances)
        ):
            raise ValueError("La matriz tiene que ser cuadrada y del mismo tamaño")

    @property
    def size(self) -> int:
        return len(self.durations)


@dataclass(frozen=True, slots=True)
class PlannedStop:
    shipment_id: str
    location: Location
    arrival_seconds: int
    load_after_kg: float


@dataclass(frozen=True, slots=True)
class PlannedRoute:
    """Ruta de un vehículo. ``load_kg`` es la carga con la que sale del depósito."""

    vehicle_id: str
    stops: tuple[PlannedStop, ...]
    distance_m: int
    duration_s: int
    start_seconds: int
    end_seconds: int
    load_kg: float


@dataclass(frozen=True, slots=True)
class Plan:
    routes: tuple[PlannedRoute, ...]
    unassigned: tuple[str, ...]
    engine: str

    @property
    def total_distance_m(self) -> int:
        return sum(r.distance_m for r in self.routes)

    @property
    def total_duration_s(self) -> int:
        return sum(r.duration_s for r in self.routes)
