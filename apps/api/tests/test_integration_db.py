"""Tests contra PostgreSQL + PostGIS reales.

Se corren solo si está definida ``ZONDA_TEST_DATABASE_URL`` (en CI la define el workflow).
La base se borra y se migra desde cero en cada corrida.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from zonda.config import get_settings
from zonda.infrastructure.db.session import get_session
from zonda.main import create_app

DATABASE_URL = os.environ.get("ZONDA_TEST_DATABASE_URL")
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DATABASE_URL is None, reason="falta ZONDA_TEST_DATABASE_URL"),
]

API_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    assert DATABASE_URL is not None
    os.environ["ZONDA_DATABASE_URL"] = DATABASE_URL
    get_settings.cache_clear()

    engine = create_engine(DATABASE_URL)
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))

    config = Config(str(API_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(API_DIR / "alembic"))
    command.upgrade(config, "head")

    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override() -> Iterator[Session]:
        with factory() as session:
            yield session

    app = create_app()
    app.dependency_overrides[get_session] = override
    with TestClient(app) as test_client:
        yield test_client

    # Comprobamos también que la migración se puede deshacer.
    command.downgrade(config, "base")
    engine.dispose()
    get_settings.cache_clear()


def test_full_flow(client: TestClient) -> None:
    depot = client.post(
        "/api/depots",
        json={"name": "Centro", "location": {"lat": -32.8895, "lon": -68.8458}},
    )
    assert depot.status_code == 201, depot.text
    depot_id = depot.json()["id"]
    assert depot.json()["location"] == {"lat": -32.8895, "lon": -68.8458}

    vehicle = client.post(
        "/api/vehicles",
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
        json={"name": "Otra", "plate": "AB123CD", "depot_id": depot_id, "capacity_kg": 10},
    )
    assert duplicate.status_code == 409

    for i, (lat, lon) in enumerate([(-32.8908, -68.8272), (-32.9268, -68.8445)], start=1):
        shipment = client.post(
            "/api/shipments",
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

    listed = client.get("/api/shipments", params={"status": "pending"})
    assert len(listed.json()) == 2

    # Capacidad 50 kg y dos envíos de 30: entra uno y el otro queda sin asignar.
    plan = client.post("/api/plans", json={})
    assert plan.status_code == 200, plan.text
    body = plan.json()
    assert len(body["routes"]) == 1
    assert len(body["routes"][0]["stops"]) == 1
    assert len(body["unassigned"]) == 1

    blocked = client.delete(f"/api/depots/{depot_id}")
    assert blocked.status_code == 409


def test_not_found(client: TestClient) -> None:
    missing = "00000000-0000-0000-0000-000000000000"
    assert client.get(f"/api/depots/{missing}").status_code == 404
    assert client.get(f"/api/shipments/{missing}").status_code == 404
