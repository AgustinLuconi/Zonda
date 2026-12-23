"""Tests contra PostgreSQL + PostGIS reales.

Se corren solo si está definida ``ZONDA_TEST_DATABASE_URL`` (en CI la define el workflow).
La base se borra y se migra desde cero en cada corrida.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from zonda.api.deps import get_geocoder, get_geometry_provider
from zonda.api.routers.auth import get_login_limiter
from zonda.application.planning import PlanRoutes
from zonda.cli import create_admin
from zonda.config import get_settings
from zonda.domain.geocoding import GeocodeMatch, GeocodeQuery, GeocodeResult
from zonda.domain.models import Location
from zonda.infrastructure.db.jobs import fail_stale, run_pending
from zonda.infrastructure.db.models import JobKind, JobStatus, PlanJobRow
from zonda.infrastructure.db.session import get_engine, get_session, get_sessionmaker
from zonda.infrastructure.optimization.greedy import GreedyOptimizer
from zonda.infrastructure.routing.geometry import NoGeometry
from zonda.infrastructure.routing.haversine import HaversineMatrixProvider
from zonda.main import create_app

DATABASE_URL = os.environ.get("ZONDA_TEST_DATABASE_URL")
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DATABASE_URL is None, reason="falta ZONDA_TEST_DATABASE_URL"),
]

API_DIR = Path(__file__).resolve().parents[1]
ADMIN_EMAIL = "admin@zonda.test"
ADMIN_PASSWORD = "clave-admin-segura"


class FakeGeocoder:
    """Encuentra solo las direcciones que dicen "Mendoza"."""

    name = "fake"

    def geocode_many(self, queries: list[GeocodeQuery]) -> list[GeocodeMatch]:
        return [
            GeocodeMatch.found(GeocodeResult(Location(-32.9, -68.85), q.address.upper()))
            if "Mendoza" in q.address
            else GeocodeMatch.not_found()
            for q in queries
        ]


def _clear_caches() -> None:
    get_login_limiter.cache_clear()
    get_settings.cache_clear()
    get_engine.cache_clear()
    get_sessionmaker.cache_clear()


@pytest.fixture(scope="module")
def client(tmp_path_factory: pytest.TempPathFactory) -> Iterator[TestClient]:
    assert DATABASE_URL is not None
    os.environ["ZONDA_DATABASE_URL"] = DATABASE_URL
    os.environ["ZONDA_MEDIA_DIR"] = str(tmp_path_factory.mktemp("media"))
    _clear_caches()

    engine = create_engine(DATABASE_URL)
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))

    config = Config(str(API_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(API_DIR / "alembic"))
    command.upgrade(config, "head")
    create_admin(ADMIN_EMAIL, "Admin Zonda", ADMIN_PASSWORD)

    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override() -> Iterator[Session]:
        with factory() as session:
            yield session

    app = create_app()
    app.dependency_overrides[get_session] = override
    app.dependency_overrides[get_geocoder] = FakeGeocoder
    with TestClient(app) as test_client:
        yield test_client

    # Comprobamos también que la migración se puede deshacer.
    command.downgrade(config, "base")
    engine.dispose()
    get_engine().dispose()
    _clear_caches()


def login(client: TestClient, email: str, password: str) -> dict[str, str]:
    response = client.post("/api/auth/login", data={"username": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture(scope="module")
def admin(client: TestClient) -> dict[str, str]:
    return login(client, ADMIN_EMAIL, ADMIN_PASSWORD)


def test_login_and_me(client: TestClient, admin: dict[str, str]) -> None:
    me = client.get("/api/auth/me", headers=admin)
    assert me.json()["role"] == "admin"
    # El email no distingue mayúsculas.
    login(client, "ADMIN@zonda.test", ADMIN_PASSWORD)


def test_login_rejects_bad_credentials(client: TestClient) -> None:
    for email, password in [(ADMIN_EMAIL, "incorrecta-123"), ("nadie@zonda.test", "x" * 12)]:
        response = client.post("/api/auth/login", data={"username": email, "password": password})
        assert response.status_code == 401
        assert response.json()["detail"] == "Email o contraseña incorrectos"


def test_login_locks_after_repeated_failures(client: TestClient) -> None:
    get_login_limiter().clear()
    email = "nadie.bloqueo@zonda.test"
    try:
        for _ in range(5):
            response = client.post("/api/auth/login", data={"username": email, "password": "mal"})
            assert response.status_code == 401
        blocked = client.post("/api/auth/login", data={"username": email, "password": "mal"})
        assert blocked.status_code == 429
        assert "Demasiados intentos" in blocked.json()["detail"]
        assert int(blocked.headers["Retry-After"]) > 0
        # Desde la misma IP también se frena a otro email hasta que pase el rato.
        other = client.post(
            "/api/auth/login", data={"username": ADMIN_EMAIL, "password": ADMIN_PASSWORD}
        )
        assert other.status_code == 429
    finally:
        get_login_limiter().clear()
    assert (
        client.post(
            "/api/auth/login", data={"username": ADMIN_EMAIL, "password": ADMIN_PASSWORD}
        ).status_code
        == 200
    )


def test_roles_and_user_management(client: TestClient, admin: dict[str, str]) -> None:
    created = client.post(
        "/api/users",
        headers=admin,
        json={
            "email": "Chofer@Zonda.test",
            "full_name": "Chofer Uno",
            "password": "clave-chofer-1",
            "role": "driver",
        },
    )
    assert created.status_code == 201, created.text
    driver_id = created.json()["id"]
    assert created.json()["email"] == "chofer@zonda.test"

    short = client.post(
        "/api/users",
        headers=admin,
        json={"email": "x@zonda.test", "full_name": "X", "password": "corta", "role": "driver"},
    )
    assert short.status_code == 422

    driver = login(client, "chofer@zonda.test", "clave-chofer-1")
    assert client.get("/api/shipments", headers=driver).status_code == 403
    assert client.get("/api/users", headers=driver).status_code == 403

    # Lo pasamos a despachante: el cambio vale con el mismo token.
    promoted = client.patch(f"/api/users/{driver_id}", headers=admin, json={"role": "dispatcher"})
    assert promoted.json()["role"] == "dispatcher"
    assert client.get("/api/shipments", headers=driver).status_code == 200
    # Un despachante lee la flota pero no la modifica.
    assert client.get("/api/depots", headers=driver).status_code == 200
    depot = {"name": "X", "location": {"lat": -32.9, "lon": -68.8}}
    assert client.post("/api/depots", headers=driver, json=depot).status_code == 403

    # Desactivado, su token deja de servir.
    client.patch(f"/api/users/{driver_id}", headers=admin, json={"is_active": False})
    assert client.get("/api/auth/me", headers=driver).status_code == 401
    rejected = client.post(
        "/api/auth/login", data={"username": "chofer@zonda.test", "password": "clave-chofer-1"}
    )
    assert rejected.status_code == 401


def test_admin_cannot_lock_themselves_out(client: TestClient, admin: dict[str, str]) -> None:
    me = client.get("/api/auth/me", headers=admin).json()
    for change in ({"role": "driver"}, {"is_active": False}):
        response = client.patch(f"/api/users/{me['id']}", headers=admin, json=change)
        assert response.status_code == 409


def test_everything_requires_login(client: TestClient) -> None:
    for path in (
        "/api/depots",
        "/api/vehicles",
        "/api/shipments",
        "/api/plans",
        "/api/plan-jobs/00000000-0000-0000-0000-000000000000",
        "/api/users",
        "/api/auth/me",
    ):
        assert client.get(path).status_code == 401, path


def test_full_flow(client: TestClient, admin: dict[str, str]) -> None:
    depot = client.post(
        "/api/depots",
        headers=admin,
        json={"name": "Centro", "location": {"lat": -32.8895, "lon": -68.8458}},
    )
    assert depot.status_code == 201, depot.text
    depot_id = depot.json()["id"]
    assert depot.json()["location"] == {"lat": -32.8895, "lon": -68.8458}

    vehicle = client.post(
        "/api/vehicles",
        headers=admin,
        json={
            "name": "Camioneta 1",
            "plate": "AB123CD",
            "depot_id": depot_id,
            "capacity_kg": 50,
            "shift": {"start": "08:00", "end": "17:00"},
        },
    )
    assert vehicle.status_code == 201, vehicle.text
    assert vehicle.json()["shift"] == {"start": "08:00", "end": "17:00"}

    duplicate = client.post(
        "/api/vehicles",
        headers=admin,
        json={"name": "Otra", "plate": "AB123CD", "depot_id": depot_id, "capacity_kg": 10},
    )
    assert duplicate.status_code == 409

    for i, (lat, lon) in enumerate([(-32.8908, -68.8272), (-32.9268, -68.8445)], start=1):
        shipment = client.post(
            "/api/shipments",
            headers=admin,
            json={
                "reference": f"ENV-{i}",
                "recipient_name": f"Cliente {i}",
                "address": f"Calle {i}",
                "location": {"lat": lat, "lon": lon},
                "weight_kg": 30,
                "time_window": {"start": "09:00", "end": "13:00"} if i == 1 else None,
            },
        )
        assert shipment.status_code == 201, shipment.text
        assert shipment.json()["status"] == "pending"

    listed = client.get("/api/shipments", headers=admin, params={"status": "pending"})
    assert len(listed.json()) == 2

    # Capacidad 50 kg y dos envíos de 30: entra uno y el otro queda sin asignar.
    plan = client.post(
        "/api/plans", headers=admin, json={"service_date": "2026-12-23", "name": "Martes"}
    )
    assert plan.status_code == 201, plan.text
    body = plan.json()
    plan_id = body["id"]
    assert body["status"] == "draft"
    assert body["name"] == "Martes"
    assert body["service_date"] == "2026-12-23"
    assert (body["route_count"], body["stop_count"], body["unassigned_count"]) == (1, 1, 1)
    route = body["routes"][0]
    assert route["vehicle_name"] == "Camioneta 1"
    assert route["geometry"] is None  # sin OSRM el mapa une las paradas en línea recta
    stop = route["stops"][0]
    assert stop["sequence"] == 1
    assert stop["reference"].startswith("ENV-")
    assert body["unassigned"][0]["reference"].startswith("ENV-")
    assert body["depots"][0]["name"] == "Centro"

    # Queda guardado: se lista y se vuelve a leer igual.
    listed_plans = client.get("/api/plans", headers=admin).json()
    assert [p["id"] for p in listed_plans] == [plan_id]
    assert client.get(f"/api/plans/{plan_id}", headers=admin).json() == body

    # Ajuste manual: el envío que no entraba se suma a la ruta. Se pasa de capacidad y avisa.
    both = [stop["shipment_id"], body["unassigned"][0]["shipment_id"]]
    adjusted = client.put(
        f"/api/plans/{plan_id}/routes",
        headers=admin,
        json={"routes": [{"vehicle_id": route["vehicle_id"], "shipment_ids": both}]},
    )
    assert adjusted.status_code == 200, adjusted.text
    adjusted_body = adjusted.json()
    assert adjusted_body["engine"] == "manual"
    assert adjusted_body["unassigned"] == []
    assert [s["shipment_id"] for s in adjusted_body["routes"][0]["stops"]] == both
    assert adjusted_body["routes"][0]["load_kg"] == 60
    assert any("capacidad" in w for w in adjusted_body["routes"][0]["warnings"])

    # Envíos repetidos o ajenos al plan se rechazan.
    for routes in (
        [{"vehicle_id": route["vehicle_id"], "shipment_ids": [both[0], both[0]]}],
        [{"vehicle_id": route["vehicle_id"], "shipment_ids": [vehicle.json()["id"]]}],
    ):
        bad = client.put(f"/api/plans/{plan_id}/routes", headers=admin, json={"routes": routes})
        assert bad.status_code == 422, bad.text

    # Volver a optimizar deja otra vez una ruta sin avisos y un envío sin asignar.
    reoptimized = client.post(f"/api/plans/{plan_id}/reoptimize", headers=admin)
    assert reoptimized.status_code == 200, reoptimized.text
    assert reoptimized.json()["routes"][0]["warnings"] == []
    assert reoptimized.json()["unassigned_count"] == 1
    body = reoptimized.json()
    route = body["routes"][0]
    stop = route["stops"][0]

    # Confirmar pasa el envío de la ruta a "planificado"; el que no entró sigue pendiente.
    confirmed = client.post(f"/api/plans/{plan_id}/confirm", headers=admin)
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["status"] == "confirmed"
    assert confirmed.json()["confirmed_at"] is not None
    statuses = {
        s["reference"]: s["status"] for s in client.get("/api/shipments", headers=admin).json()
    }
    assert statuses[stop["reference"]] == "planned"
    assert statuses[body["unassigned"][0]["reference"]] == "pending"

    assert client.post(f"/api/plans/{plan_id}/confirm", headers=admin).status_code == 409
    assert client.delete(f"/api/plans/{plan_id}", headers=admin).status_code == 409
    # Un plan confirmado ya no se ajusta.
    locked = client.put(f"/api/plans/{plan_id}/routes", headers=admin, json={"routes": []})
    assert locked.status_code == 409
    assert client.post(f"/api/plans/{plan_id}/reoptimize", headers=admin).status_code == 409

    # Otro plan con el envío ya planificado no se puede confirmar.
    other = client.post(
        "/api/plans", headers=admin, json={"shipment_ids": [stop["shipment_id"]]}
    ).json()
    clash = client.post(f"/api/plans/{other['id']}/confirm", headers=admin)
    assert clash.status_code == 409
    assert stop["reference"] in clash.json()["detail"]
    assert client.delete(f"/api/plans/{other['id']}", headers=admin).status_code == 204
    assert client.get(f"/api/plans/{other['id']}", headers=admin).status_code == 404

    # Un vehículo o depósito usado en un plan no se puede borrar.
    blocked = client.delete(f"/api/depots/{depot_id}", headers=admin)
    assert blocked.status_code == 409
    vehicle_id = vehicle.json()["id"]
    assert client.delete(f"/api/vehicles/{vehicle_id}", headers=admin).status_code == 409

    # Anular devuelve el envío a pendiente; después el plan se puede borrar.
    cancelled = client.post(f"/api/plans/{plan_id}/cancel", headers=admin)
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"
    statuses = {
        s["reference"]: s["status"] for s in client.get("/api/shipments", headers=admin).json()
    }
    assert statuses[stop["reference"]] == "pending"
    assert client.post(f"/api/plans/{plan_id}/cancel", headers=admin).status_code == 409
    assert client.delete(f"/api/plans/{plan_id}", headers=admin).status_code == 204
    assert client.get("/api/plans", headers=admin).json() == []


def test_plan_needs_fleet_and_shipments(client: TestClient, admin: dict[str, str]) -> None:
    missing = client.post(
        "/api/plans",
        headers=admin,
        json={"vehicle_ids": ["00000000-0000-0000-0000-000000000000"]},
    )
    assert missing.status_code == 422
    nothing = client.post(
        "/api/plans",
        headers=admin,
        json={"shipment_ids": ["00000000-0000-0000-0000-000000000000"]},
    )
    assert nothing.status_code == 422
    assert "envíos" in nothing.json()["detail"]
    assert (
        client.get("/api/plans/00000000-0000-0000-0000-000000000000", headers=admin).status_code
        == 404
    )


def test_not_found(client: TestClient, admin: dict[str, str]) -> None:
    missing = "00000000-0000-0000-0000-000000000000"
    assert client.get(f"/api/depots/{missing}", headers=admin).status_code == 404
    assert client.get(f"/api/shipments/{missing}", headers=admin).status_code == 404


CSV = (
    "referencia;destinatario;direccion;lat;lon;peso_kg\n"
    "CSV-1;Ana;Calle 1;-32,89;-68,84;2\n"
    "CSV-2;Beto;Calle 2;-32,91;-68,85;4,5\n"
)


def _upload(client: TestClient, headers: dict[str, str], text: str, dry_run: bool):  # type: ignore[no-untyped-def]
    return client.post(
        "/api/shipments/import",
        headers=headers,
        params={"dry_run": str(dry_run).lower()},
        files={"file": ("envios.csv", text.encode(), "text/csv")},
    )


def test_csv_import(client: TestClient, admin: dict[str, str]) -> None:
    preview = _upload(client, admin, CSV, dry_run=True)
    assert preview.status_code == 200, preview.text
    assert preview.json() == {
        "dry_run": True,
        "total_rows": 2,
        "valid_rows": 2,
        "created": 0,
        "geocoded": 0,
        "errors": [],
    }
    assert client.get("/api/shipments", headers=admin, params={"status": "pending"}).json()

    done = _upload(client, admin, CSV, dry_run=False).json()
    assert done["created"] == 2
    refs = {s["reference"] for s in client.get("/api/shipments", headers=admin).json()}
    assert {"CSV-1", "CSV-2"} <= refs

    # Subirlo de nuevo choca con las referencias que ya existen y no guarda nada.
    again = _upload(client, admin, CSV, dry_run=False).json()
    assert again["created"] == 0
    assert [e["row"] for e in again["errors"]] == [2, 3]

    # Un error en una fila frena todo el archivo.
    mixed = CSV.replace("CSV-1", "CSV-3").replace("CSV-2;Beto", "CSV-4;")
    result = _upload(client, admin, mixed, dry_run=False).json()
    assert result["created"] == 0
    refs = {s["reference"] for s in client.get("/api/shipments", headers=admin).json()}
    assert "CSV-3" not in refs

    bad = _upload(client, admin, "hola;chau\n1;2\n", dry_run=True)
    assert bad.status_code == 422

    template = client.get("/api/shipments/import/template", headers=admin)
    assert template.headers["content-type"].startswith("text/csv")


def test_geocoding_and_manual_location(client: TestClient, admin: dict[str, str]) -> None:
    text = (
        "referencia;destinatario;direccion\n"
        "GEO-1;Ana;San Martín 1200, Mendoza\n"
        "GEO-2;Beto;Calle Inventada 1\n"
    )
    preview = _upload(client, admin, text, dry_run=True).json()
    assert preview["geocoded"] == 1
    assert preview["errors"] == [
        {
            "row": 3,
            "field": "direccion",
            "message": "No encontramos la dirección: revisala o agregá lat y lon",
        }
    ]

    ok = _upload(client, admin, text.splitlines()[0] + "\n" + text.splitlines()[1] + "\n", False)
    assert ok.json()["created"] == 1
    shipment = next(
        s for s in client.get("/api/shipments", headers=admin).json() if s["reference"] == "GEO-1"
    )
    assert shipment["location_source"] == "geocoded"

    moved = client.put(
        f"/api/shipments/{shipment['id']}/location",
        headers=admin,
        json={"location": {"lat": -32.88, "lon": -68.84}},
    )
    assert moved.status_code == 200
    assert moved.json()["location"] == {"lat": -32.88, "lon": -68.84}
    assert moved.json()["location_source"] == "manual"

    # Alta suelta sin coordenadas.
    single = client.post(
        "/api/shipments",
        headers=admin,
        json={"reference": "GEO-3", "recipient_name": "Ceci", "address": "Las Heras 5, Mendoza"},
    )
    assert single.status_code == 201
    assert single.json()["location_source"] == "geocoded"
    unknown = client.post(
        "/api/shipments",
        headers=admin,
        json={"reference": "GEO-4", "recipient_name": "Dani", "address": "Calle Inventada 2"},
    )
    assert unknown.status_code == 422

    found = client.post("/api/geocode", headers=admin, json={"address": "Belgrano 10, Mendoza"})
    assert found.json()["normalized_address"] == "BELGRANO 10, MENDOZA"
    missing = client.post("/api/geocode", headers=admin, json={"address": "Calle Inventada"})
    assert missing.status_code == 404


def test_driver_view(client: TestClient, admin: dict[str, str]) -> None:
    driver = client.post(
        "/api/users",
        headers=admin,
        json={
            "email": "ruta.chofer@zonda.test",
            "full_name": "Chofer Uno",
            "password": "clave-chofer-segura",
            "role": "driver",
        },
    )
    assert driver.status_code == 201, driver.text
    driver_id = driver.json()["id"]
    me = client.get("/api/auth/me", headers=admin).json()

    depot = client.post(
        "/api/depots",
        headers=admin,
        json={"name": "Depósito chofer", "location": {"lat": -32.8895, "lon": -68.8458}},
    ).json()
    vehicles = [
        client.post(
            "/api/vehicles",
            headers=admin,
            json={"name": f"Moto {i}", "depot_id": depot["id"], "capacity_kg": 50},
        ).json()
        for i in (1, 2)
    ]

    # Solo un usuario chofer, y cada chofer maneja un solo vehículo.
    not_driver = client.put(
        f"/api/vehicles/{vehicles[0]['id']}/driver", headers=admin, json={"driver_id": me["id"]}
    )
    assert not_driver.status_code == 422
    assigned = client.put(
        f"/api/vehicles/{vehicles[0]['id']}/driver", headers=admin, json={"driver_id": driver_id}
    )
    assert assigned.status_code == 200, assigned.text
    assert assigned.json()["driver_id"] == driver_id
    twice = client.put(
        f"/api/vehicles/{vehicles[1]['id']}/driver", headers=admin, json={"driver_id": driver_id}
    )
    assert twice.status_code == 409

    shipment_ids = []
    for i, (lat, lon) in enumerate([(-32.8908, -68.8272), (-32.9268, -68.8445)], start=1):
        created = client.post(
            "/api/shipments",
            headers=admin,
            json={
                "reference": f"CHOF-{i}",
                "recipient_name": f"Cliente {i}",
                "address": f"Calle {i}",
                "location": {"lat": lat, "lon": lon},
                "weight_kg": 5,
                "time_window": {"start": "09:00", "end": "13:00"} if i == 1 else None,
            },
        )
        shipment_ids.append(created.json()["id"])

    headers = login(client, "ruta.chofer@zonda.test", "clave-chofer-segura")
    day = "2026-12-24"
    empty = client.get("/api/driver/route", headers=headers, params={"date": day})
    assert empty.status_code == 200, empty.text
    assert empty.json()["vehicle_name"] == "Moto 1"
    assert empty.json()["route"] is None

    plan = client.post(
        "/api/plans",
        headers=admin,
        json={
            "service_date": day,
            "vehicle_ids": [vehicles[0]["id"]],
            "shipment_ids": shipment_ids,
        },
    ).json()
    # Un borrador todavía no le aparece al chofer.
    assert (
        client.get("/api/driver/route", headers=headers, params={"date": day}).json()["route"]
        is None
    )
    assert client.post(f"/api/plans/{plan['id']}/confirm", headers=admin).status_code == 200

    route = client.get("/api/driver/route", headers=headers, params={"date": day}).json()["route"]
    assert route["vehicle_name"] == "Moto 1"
    assert route["depot_name"] == "Depósito chofer"
    assert sorted(s["reference"] for s in route["stops"]) == ["CHOF-1", "CHOF-2"]
    assert [s["sequence"] for s in route["stops"]] == [1, 2]
    with_window = next(s for s in route["stops"] if s["reference"] == "CHOF-1")
    assert with_window["time_window"] == {"start": "09:00", "end": "13:00"}

    first, second = route["stops"]
    # Un archivo que no es imagen se rechaza y la parada sigue pendiente.
    fake = client.post(
        f"/api/driver/stops/{first['id']}/delivered",
        headers=headers,
        files={"photo": ("foto.jpg", b"<html>no soy una foto</html>", "image/jpeg")},
    )
    assert fake.status_code == 422, fake.text
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    delivered = client.post(
        f"/api/driver/stops/{first['id']}/delivered",
        headers=headers,
        data={"received_by": "  Portero Juan "},
        files={
            "photo": ("foto.png", png, "image/png"),
            "signature": ("firma.png", png, "image/png"),
        },
    )
    assert delivered.status_code == 200, delivered.text
    body = delivered.json()
    assert body["status"] == "delivered"
    assert body["received_by"] == "Portero Juan"
    assert body["has_photo"] and body["has_signature"]
    own_photo = client.get(f"/api/driver/stops/{first['id']}/photo", headers=headers)
    assert own_photo.status_code == 200
    assert own_photo.content == png
    assert own_photo.headers["content-type"] == "image/png"
    failed = client.post(
        f"/api/driver/stops/{second['id']}/failed",
        headers=headers,
        json={"reason": "No había nadie"},
    )
    assert failed.json()["status"] == "failed"
    assert failed.json()["note"] == "No había nadie"

    statuses = {
        s["reference"]: s["status"] for s in client.get("/api/shipments", headers=admin).json()
    }
    assert statuses[first["reference"]] == "delivered"
    assert statuses[second["reference"]] == "failed"
    detail = client.get(f"/api/plans/{plan['id']}", headers=admin).json()
    assert {s["status"] for s in detail["routes"][0]["stops"]} == {"delivered", "failed"}
    done = next(s for s in detail["routes"][0]["stops"] if s["status"] == "delivered")
    assert done["received_by"] == "Portero Juan"
    assert done["id"] == first["id"]
    staff_photo = client.get(f"/api/plans/{plan['id']}/stops/{done['id']}/signature", headers=admin)
    assert staff_photo.status_code == 200
    assert staff_photo.content == png
    missing = client.get(f"/api/plans/{plan['id']}/stops/{second['id']}/photo", headers=admin)
    assert missing.status_code == 404

    # Con paradas hechas, el plan ya no se anula.
    assert client.post(f"/api/plans/{plan['id']}/cancel", headers=admin).status_code == 409

    # Deshacer vuelve la parada a pendiente y el envío a planificado.
    reset = client.post(f"/api/driver/stops/{second['id']}/reset", headers=headers)
    assert reset.json()["status"] == "pending"
    statuses = {
        s["reference"]: s["status"] for s in client.get("/api/shipments", headers=admin).json()
    }
    assert statuses[second["reference"]] == "planned"

    # Cada uno ve lo suyo: el chofer no planifica y el despacho no usa la vista del chofer.
    assert client.get("/api/plans", headers=headers).status_code == 403
    assert client.get("/api/driver/route", headers=admin).status_code == 403

    # Otro chofer no puede marcar paradas ajenas.
    client.post(
        "/api/users",
        headers=admin,
        json={
            "email": "ruta.chofer2@zonda.test",
            "full_name": "Chofer Dos",
            "password": "clave-chofer-segura",
            "role": "driver",
        },
    )
    other = login(client, "ruta.chofer2@zonda.test", "clave-chofer-segura")
    stolen = client.post(f"/api/driver/stops/{first['id']}/reset", headers=other)
    assert stolen.status_code == 404
    assert client.get(f"/api/driver/stops/{first['id']}/photo", headers=other).status_code == 404

    # Deshacer la entrega borra la foto y la firma.
    undone = client.post(f"/api/driver/stops/{first['id']}/reset", headers=headers).json()
    assert not undone["has_photo"] and not undone["has_signature"]
    assert undone["received_by"] is None
    assert client.get(f"/api/driver/stops/{first['id']}/photo", headers=headers).status_code == 404


def test_plan_saves_street_geometry(client: TestClient, admin: dict[str, str]) -> None:
    class FakeStreets:
        name = "fake"

        def geometry(self, points: list[Location]) -> list[tuple[float, float]]:
            # Un punto intermedio entre cada par, como haría un recorrido por calles.
            coords: list[tuple[float, float]] = []
            for a, b in zip(points, points[1:], strict=False):
                coords += [(a.lon, a.lat), ((a.lon + b.lon) / 2, (a.lat + b.lat) / 2)]
            return [*coords, (points[-1].lon, points[-1].lat)]

    app = client.app
    app.dependency_overrides[get_geometry_provider] = FakeStreets  # type: ignore[attr-defined]
    try:
        depot = client.post(
            "/api/depots",
            headers=admin,
            json={"name": "Depósito calles", "location": {"lat": -32.88, "lon": -68.84}},
        ).json()
        vehicle = client.post(
            "/api/vehicles",
            headers=admin,
            json={"name": "Furgón calles", "depot_id": depot["id"], "capacity_kg": 100},
        ).json()
        shipment = client.post(
            "/api/shipments",
            headers=admin,
            json={
                "reference": "CALLE-1",
                "recipient_name": "Cliente",
                "address": "Calle 1",
                "location": {"lat": -32.9, "lon": -68.86},
            },
        ).json()
        plan = client.post(
            "/api/plans",
            headers=admin,
            json={"vehicle_ids": [vehicle["id"]], "shipment_ids": [shipment["id"]]},
        ).json()
        geometry = plan["routes"][0]["geometry"]
        # Depósito, punto medio, parada, punto medio, depósito.
        assert len(geometry) == 5
        assert geometry[0] == [-68.84, -32.88]
        assert geometry[2] == [-68.86, -32.9]
        reread = client.get(f"/api/plans/{plan['id']}", headers=admin).json()
        assert reread["routes"][0]["geometry"] == geometry
        client.delete(f"/api/plans/{plan['id']}", headers=admin)
    finally:
        del app.dependency_overrides[get_geometry_provider]  # type: ignore[attr-defined]


def test_plan_jobs_in_background(client: TestClient, admin: dict[str, str]) -> None:
    assert DATABASE_URL is not None
    factory = sessionmaker(bind=create_engine(DATABASE_URL), expire_on_commit=False)
    planner = PlanRoutes(HaversineMatrixProvider(), GreedyOptimizer())

    depot = client.post(
        "/api/depots",
        headers=admin,
        json={"name": "Depósito cola", "location": {"lat": -32.88, "lon": -68.84}},
    ).json()
    vehicle = client.post(
        "/api/vehicles",
        headers=admin,
        json={"name": "Camión cola", "depot_id": depot["id"], "capacity_kg": 500},
    ).json()
    shipment_ids = [
        client.post(
            "/api/shipments",
            headers=admin,
            json={
                "reference": f"COLA-{i}",
                "recipient_name": "Cliente",
                "address": "Calle",
                "location": {"lat": -32.9 - i / 100, "lon": -68.85},
            },
        ).json()["id"]
        for i in (1, 2)
    ]
    request = {
        "service_date": "2026-12-30",
        "vehicle_ids": [vehicle["id"]],
        "shipment_ids": shipment_ids,
    }

    # El pedido queda en cola y vuelve enseguida, sin calcular nada.
    queued = client.post("/api/plan-jobs", headers=admin, json=request)
    assert queued.status_code == 202, queued.text
    job = queued.json()
    assert job["status"] == "queued" and job["plan_id"] is None

    # El proceso de segundo plano lo calcula y el plan queda guardado como borrador.
    assert run_pending(factory, planner, NoGeometry()) == 1
    done = client.get(f"/api/plan-jobs/{job['id']}", headers=admin).json()
    assert done["status"] == "done", done
    assert done["finished_at"] is not None
    plan = client.get(f"/api/plans/{done['plan_id']}", headers=admin).json()
    assert plan["status"] == "draft"
    assert plan["service_date"] == "2026-12-30"
    assert plan["stop_count"] == 2

    # Re-optimizar en segundo plano; un segundo pedido igual no duplica el cálculo.
    again = client.post(
        "/api/plan-jobs", headers=admin, json={"kind": "reoptimize", "plan_id": plan["id"]}
    ).json()
    same = client.post(
        "/api/plan-jobs", headers=admin, json={"kind": "reoptimize", "plan_id": plan["id"]}
    ).json()
    assert same["id"] == again["id"]
    assert run_pending(factory, planner, NoGeometry()) == 1
    assert client.get(f"/api/plan-jobs/{again['id']}", headers=admin).json()["status"] == "done"

    # Si el plan se confirma antes de que el proceso llegue, el cálculo falla con un motivo claro.
    late = client.post(
        "/api/plan-jobs", headers=admin, json={"kind": "reoptimize", "plan_id": plan["id"]}
    ).json()
    assert client.post(f"/api/plans/{plan['id']}/confirm", headers=admin).status_code == 200
    assert run_pending(factory, planner, NoGeometry()) == 1
    failed = client.get(f"/api/plan-jobs/{late['id']}", headers=admin).json()
    assert failed["status"] == "failed"
    assert "borrador" in failed["error"]

    # Lo que se puede revisar antes de encolar se rechaza enseguida.
    no_plan = client.post("/api/plan-jobs", headers=admin, json={"kind": "reoptimize"})
    assert no_plan.status_code == 422
    missing = client.post(
        "/api/plan-jobs",
        headers=admin,
        json={"kind": "reoptimize", "plan_id": "00000000-0000-0000-0000-000000000000"},
    )
    assert missing.status_code == 404
    confirmed = client.post(
        "/api/plan-jobs", headers=admin, json={"kind": "reoptimize", "plan_id": plan["id"]}
    )
    assert confirmed.status_code == 409
    nothing = client.post(
        "/api/plan-jobs",
        headers=admin,
        json={"shipment_ids": ["00000000-0000-0000-0000-000000000000"]},
    )
    assert nothing.status_code == 422
    assert (
        client.get("/api/plan-jobs/00000000-0000-0000-0000-000000000000", headers=admin).status_code
        == 404
    )

    # Un cálculo que quedó "running" de un proceso cortado se marca como fallido.
    with factory() as session:
        stuck = PlanJobRow(
            kind=JobKind.CREATE,
            status=JobStatus.RUNNING,
            params={},
            started_at=datetime.now(UTC) - timedelta(hours=1),
        )
        session.add(stuck)
        session.commit()
        stuck_id = stuck.id
    assert fail_stale(factory, timedelta(minutes=15)) == 1
    stuck_job = client.get(f"/api/plan-jobs/{stuck_id}", headers=admin).json()
    assert stuck_job["status"] == "failed"
    assert "interrumpió" in stuck_job["error"]


def test_live_location_and_late_marks(client: TestClient, admin: dict[str, str]) -> None:
    created = client.post(
        "/api/users",
        headers=admin,
        json={
            "email": "vivo.chofer@zonda.test",
            "full_name": "Chofer En Vivo",
            "password": "clave-chofer-vivo",
            "role": "driver",
        },
    )
    assert created.status_code == 201, created.text
    headers = login(client, "vivo.chofer@zonda.test", "clave-chofer-vivo")

    # Sin vehículo asignado no hay dónde guardar la posición.
    assert (
        client.post("/api/driver/location", headers=headers, json={"lat": -32.9, "lon": -68.8})
    ).status_code == 409

    depot = client.post(
        "/api/depots",
        headers=admin,
        json={"name": "Depósito vivo", "location": {"lat": -32.88, "lon": -68.83}},
    ).json()
    vehicle = client.post(
        "/api/vehicles",
        headers=admin,
        json={"name": "Furgón vivo", "depot_id": depot["id"], "capacity_kg": 300},
    ).json()
    assigned = client.put(
        f"/api/vehicles/{vehicle['id']}/driver",
        headers=admin,
        json={"driver_id": created.json()["id"]},
    )
    assert assigned.status_code == 200, assigned.text

    now = datetime.now(UTC)
    sent = client.post(
        "/api/driver/location",
        headers=headers,
        json={"lat": -32.9, "lon": -68.85, "accuracy_m": 8, "recorded_at": now.isoformat()},
    )
    assert sent.status_code == 204, sent.text
    # Una posición vieja que llega tarde no pisa a la más nueva.
    late = client.post(
        "/api/driver/location",
        headers=headers,
        json={"lat": -33.0, "lon": -69.0, "recorded_at": (now - timedelta(minutes=5)).isoformat()},
    )
    assert late.status_code == 204

    positions = client.get("/api/tracking/positions", headers=admin)
    assert positions.status_code == 200, positions.text
    mine = next(p for p in positions.json() if p["vehicle_id"] == vehicle["id"])
    assert mine["vehicle_name"] == "Furgón vivo"
    assert mine["driver_name"] == "Chofer En Vivo"
    assert mine["location"] == {"lat": -32.9, "lon": -68.85}
    assert mine["accuracy_m"] == 8
    # El chofer no ve la flota.
    assert client.get("/api/tracking/positions", headers=headers).status_code == 403

    # Las marcas hechas sin señal guardan la hora del teléfono (y nunca una hora futura).
    shipment = client.post(
        "/api/shipments",
        headers=admin,
        json={
            "reference": "VIVO-1",
            "recipient_name": "Cliente",
            "address": "Calle",
            "location": {"lat": -32.9, "lon": -68.86},
        },
    ).json()
    day = "2026-12-26"
    plan = client.post(
        "/api/plans",
        headers=admin,
        json={
            "service_date": day,
            "vehicle_ids": [vehicle["id"]],
            "shipment_ids": [shipment["id"]],
        },
    ).json()
    assert client.post(f"/api/plans/{plan['id']}/confirm", headers=admin).status_code == 200
    stop = client.get("/api/driver/route", headers=headers, params={"date": day}).json()["route"][
        "stops"
    ][0]

    earlier = now - timedelta(hours=1)
    failed = client.post(
        f"/api/driver/stops/{stop['id']}/failed",
        headers=headers,
        json={"reason": "Cerrado", "completed_at": earlier.isoformat()},
    )
    assert failed.status_code == 200, failed.text
    assert datetime.fromisoformat(failed.json()["completed_at"]) == earlier

    delivered = client.post(
        f"/api/driver/stops/{stop['id']}/delivered",
        headers=headers,
        data={"received_by": "Portero", "completed_at": (now + timedelta(days=1)).isoformat()},
    )
    assert delivered.status_code == 200, delivered.text
    assert datetime.fromisoformat(delivered.json()["completed_at"]) <= datetime.now(UTC)
    # Mandar la misma marca otra vez (por un reintento) no da error.
    again = client.post(
        f"/api/driver/stops/{stop['id']}/delivered",
        headers=headers,
        data={"received_by": "Portero"},
    )
    assert again.status_code == 200
    assert again.json()["status"] == "delivered"
