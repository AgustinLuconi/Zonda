from fastapi.testclient import TestClient

from zonda.api.auth import get_current_user
from zonda.api.schemas import clock_to_seconds, seconds_to_clock
from zonda.domain.users import AuthenticatedUser, Role
from zonda.main import create_app


def _client_as(role: Role | None) -> TestClient:
    app = create_app()
    if role is not None:
        user = AuthenticatedUser(id="u1", email="u@zonda.test", full_name="Prueba", role=role)
        app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app)


client = _client_as(Role.DISPATCHER)

PAYLOAD = {
    "depots": [{"id": "dep", "name": "Centro", "location": {"lat": -32.8895, "lon": -68.8458}}],
    "vehicles": [
        {"id": "v1", "name": "Camioneta 1", "depot_id": "dep", "capacity_kg": 100},
    ],
    "shipments": [
        {"id": "E-1", "location": {"lat": -32.8908, "lon": -68.8272}, "weight_kg": 10},
        {
            "id": "E-2",
            "location": {"lat": -32.9268, "lon": -68.8445},
            "weight_kg": 10,
            "time_window": {"start": "09:00", "end": "12:00"},
        },
    ],
}


def test_health() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_preview_returns_routes() -> None:
    response = client.post("/api/plans/preview", json=PAYLOAD)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["engine"] == "greedy"
    assert body["unassigned"] == []
    stops = body["routes"][0]["stops"]
    assert {s["shipment_id"] for s in stops} == {"E-1", "E-2"}
    assert body["routes"][0]["start"] == "08:00"


def test_preview_rejects_bad_time_window() -> None:
    bad = {
        **PAYLOAD,
        "shipments": [
            {**PAYLOAD["shipments"][1], "time_window": {"start": "13:00", "end": "09:00"}}
        ],
    }
    assert client.post("/api/plans/preview", json=bad).status_code == 422


def test_preview_rejects_unknown_depot() -> None:
    bad = {**PAYLOAD, "vehicles": [{**PAYLOAD["vehicles"][0], "depot_id": "otro"}]}
    response = client.post("/api/plans/preview", json=bad)
    assert response.status_code == 422
    assert "depósito" in response.json()["detail"]


def test_preview_requires_login() -> None:
    response = _client_as(None).post("/api/plans/preview", json=PAYLOAD)
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_preview_is_not_for_drivers() -> None:
    response = _client_as(Role.DRIVER).post("/api/plans/preview", json=PAYLOAD)
    assert response.status_code == 403


def test_preview_with_invalid_token() -> None:
    response = _client_as(None).post(
        "/api/plans/preview", json=PAYLOAD, headers={"Authorization": "Bearer cualquiera"}
    )
    assert response.status_code == 401


def test_clock_helpers() -> None:
    assert clock_to_seconds("09:30") == 34200
    assert seconds_to_clock(34200) == "09:30"
    assert clock_to_seconds("24:00") == 86400
