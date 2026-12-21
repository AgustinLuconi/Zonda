from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from zonda.api.auth import Staff
from zonda.api.routers.shipments import NOT_FOUND_MESSAGE, GeocoderDep
from zonda.api.schemas import GeocodeIn, GeocodeOut, LocationSchema
from zonda.domain.geocoding import GeocodeQuery, GeocodingError

router = APIRouter(prefix="/geocode", tags=["direcciones"], dependencies=[Staff])


@router.post("", response_model=GeocodeOut)
def geocode(body: GeocodeIn, geocoder: GeocoderDep) -> GeocodeOut:
    """Busca una dirección y devuelve sus coordenadas aproximadas."""
    try:
        result = geocoder.geocode_many([GeocodeQuery(body.address, body.province)])[0]
    except GeocodingError as exc:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, "El servicio de direcciones no responde"
        ) from exc
    if result is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND_MESSAGE)
    return GeocodeOut(
        location=LocationSchema.from_domain(result.location),
        normalized_address=result.normalized_address,
    )
