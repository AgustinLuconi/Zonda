"""Armado de dependencias: qué motor de ruteo y qué optimizador se usan."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends

from zonda.application.planning import PlanRoutes
from zonda.config import Settings, get_settings
from zonda.domain.geocoding import Geocoder
from zonda.domain.ports import RouteGeometryProvider, RouteOptimizer, TravelMatrixProvider
from zonda.infrastructure.geocoding.georef import DisabledGeocoder, GeorefGeocoder
from zonda.infrastructure.media import MediaStore
from zonda.infrastructure.optimization.greedy import GreedyOptimizer
from zonda.infrastructure.optimization.vroom import VroomOptimizer
from zonda.infrastructure.routing.geometry import NoGeometry, OsrmGeometryProvider
from zonda.infrastructure.routing.haversine import HaversineMatrixProvider
from zonda.infrastructure.routing.osrm import OsrmMatrixProvider


def build_matrix_provider(settings: Settings) -> TravelMatrixProvider:
    if settings.matrix_provider == "osrm":
        return OsrmMatrixProvider(settings.osrm_url)
    return HaversineMatrixProvider()


def build_geometry_provider(settings: Settings) -> RouteGeometryProvider:
    # El recorrido por calles sale del mismo OSRM que calcula los tiempos.
    if settings.matrix_provider == "osrm":
        return OsrmGeometryProvider(settings.osrm_url)
    return NoGeometry()


def get_geometry_provider(
    settings: Annotated[Settings, Depends(get_settings)],
) -> RouteGeometryProvider:
    return build_geometry_provider(settings)


def build_optimizer(settings: Settings) -> RouteOptimizer:
    if settings.optimizer == "vroom":
        return VroomOptimizer(settings.vroom_url)
    return GreedyOptimizer()


def get_planner(settings: Annotated[Settings, Depends(get_settings)]) -> PlanRoutes:
    return PlanRoutes(build_matrix_provider(settings), build_optimizer(settings))


def get_geocoder(settings: Annotated[Settings, Depends(get_settings)]) -> Geocoder:
    if settings.geocoder == "georef":
        return GeorefGeocoder(settings.georef_url, settings.default_province)
    return DisabledGeocoder()


def get_media_store(settings: Annotated[Settings, Depends(get_settings)]) -> MediaStore:
    return MediaStore(settings.media_dir)
