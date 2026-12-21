"""Conversión entre ``Location`` del dominio y puntos de PostGIS."""

from __future__ import annotations

from geoalchemy2.elements import WKBElement, WKTElement
from geoalchemy2.shape import to_shape

from zonda.domain.models import Location


def to_point(location: Location) -> WKTElement:
    return WKTElement(f"POINT({location.lon} {location.lat})", srid=4326)


def from_point(value: object) -> Location:
    if isinstance(value, WKTElement | WKBElement):
        point = to_shape(value)
        return Location(lat=point.y, lon=point.x)
    raise TypeError(f"Se esperaba un punto de PostGIS, llegó {type(value).__name__}")
