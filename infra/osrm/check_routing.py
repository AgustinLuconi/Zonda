"""Prueba Zonda con OSRM y VROOM de verdad, sobre el mapa del Gran Mendoza.

1. Le pide a OSRM rutas y una matriz entre puntos conocidos y revisa que las distancias por calle
   tengan sentido comparadas con la línea recta.
2. Arma un plan por la API (con ZONDA_MATRIX_PROVIDER=osrm y ZONDA_OPTIMIZER=vroom) y revisa que
   todas las paradas queden asignadas, con recorrido por calles.

Uso: python check_routing.py --api http://localhost:8000 --osrm http://localhost:5000
Las credenciales del administrador van en ZONDA_CHECK_EMAIL y ZONDA_CHECK_PASSWORD.
Escribe un resumen en JSON en la última línea.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time

import httpx

PLACES = {
    "Plaza Independencia": (-32.8895, -68.8458),
    "Parque San Martín": (-32.8906, -68.8620),
    "Aeropuerto El Plumerillo": (-32.8317, -68.7929),
    "Plaza de Godoy Cruz": (-32.9256, -68.8445),
    "Plaza de Luján de Cuyo": (-33.0365, -68.8789),
    "Villa Nueva, Guaymallén": (-32.8960, -68.7860),
    "Plaza de Las Heras": (-32.8510, -68.8270),
    "Plaza de Maipú": (-32.9840, -68.7860),
    "Dorrego, Guaymallén": (-32.9100, -68.8100),
    "Chacras de Coria": (-32.9880, -68.8750),
}
DEPOT = (-32.9300, -68.8200)


def straight_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(
        (lon2 - lon1) / 2
    ) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


problems: list[str] = []


def check(ok: bool, message: str) -> None:
    print(("OK   " if ok else "MAL  ") + message)
    if not ok:
        problems.append(message)


def check_osrm(osrm: str) -> dict[str, object]:
    a, b = PLACES["Plaza Independencia"], PLACES["Aeropuerto El Plumerillo"]
    route = httpx.get(
        f"{osrm}/route/v1/driving/{a[1]},{a[0]};{b[1]},{b[0]}",
        params={"overview": "full", "geometries": "geojson"},
        timeout=30,
    ).json()
    check(route.get("code") == "Ok", "OSRM calcula la ruta centro → aeropuerto")
    leg = route["routes"][0]
    km, minutes = leg["distance"] / 1000, leg["duration"] / 60
    print(f"     centro → aeropuerto: {km:.1f} km por calle, {minutes:.0f} min, "
          f"{straight_km(a, b):.1f} km en línea recta")
    check(8 <= km <= 16, "la distancia por calle al aeropuerto está entre 8 y 16 km")
    check(8 <= minutes <= 30, "el tiempo al aeropuerto está entre 8 y 30 minutos")
    check(len(leg["geometry"]["coordinates"]) > 50, "la ruta trae el recorrido por calles")

    points = list(PLACES.values())
    coords = ";".join(f"{lon},{lat}" for lat, lon in points)
    started = time.perf_counter()
    table = httpx.get(
        f"{osrm}/table/v1/driving/{coords}",
        params={"annotations": "duration,distance"},
        timeout=30,
    ).json()
    table_ms = (time.perf_counter() - started) * 1000
    check(table.get("code") == "Ok", "OSRM calcula la matriz de 10 × 10")
    ratios = []
    for i, origin in enumerate(points):
        for j, dest in enumerate(points):
            if i == j:
                continue
            road = table["distances"][i][j]
            if road is None:
                problems.append(f"sin ruta entre {i} y {j}")
                continue
            ratios.append(road / 1000 / straight_km(origin, dest))
    check(len(ratios) == 90, "todos los pares tienen ruta")
    check(min(ratios) >= 0.98, f"ninguna ruta es más corta que la línea recta (mín {min(ratios):.2f})")
    check(max(ratios) <= 2.5, f"ninguna ruta da una vuelta absurda (máx {max(ratios):.2f})")
    return {
        "centro_aeropuerto_km": round(km, 1),
        "centro_aeropuerto_min": round(minutes),
        "calle_vs_recta_promedio": round(sum(ratios) / len(ratios), 2),
        "matriz_10x10_ms": round(table_ms),
    }


def check_plan(api: str) -> dict[str, object]:
    client = httpx.Client(base_url=api, timeout=120)
    token = client.post(
        "/api/auth/login",
        data={
            "username": os.environ["ZONDA_CHECK_EMAIL"],
            "password": os.environ["ZONDA_CHECK_PASSWORD"],
        },
    ).json()["access_token"]
    client.headers["Authorization"] = f"Bearer {token}"
    health = client.get("/health").json()
    check(
        health["matrix_provider"] == "osrm" and health["optimizer"] == "vroom",
        f"la API usa OSRM y VROOM ({health['matrix_provider']} + {health['optimizer']})",
    )

    depot = client.post(
        "/api/depots",
        json={"name": "Depósito Rodríguez Peña", "location": {"lat": DEPOT[0], "lon": DEPOT[1]}},
    ).json()
    vehicles = [
        client.post(
            "/api/vehicles",
            json={"name": f"Camioneta {i}", "depot_id": depot["id"], "capacity_kg": 500},
        ).json()["id"]
        for i in (1, 2)
    ]
    shipments = [
        client.post(
            "/api/shipments",
            json={
                "reference": f"MZA-{n}",
                "recipient_name": name,
                "address": name,
                "location": {"lat": lat, "lon": lon},
                "weight_kg": 10,
            },
        ).json()["id"]
        for n, (name, (lat, lon)) in enumerate(PLACES.items(), start=1)
    ]
    started = time.perf_counter()
    response = client.post(
        "/api/plans",
        json={"service_date": "2026-12-30", "vehicle_ids": vehicles, "shipment_ids": shipments},
    )
    plan_s = time.perf_counter() - started
    check(response.status_code == 201, f"la API arma el plan ({response.status_code})")
    plan = response.json()
    print(f"     motor: {plan.get('engine')}, {plan_s:.1f} s")
    check(plan["unassigned_count"] == 0, "todas las paradas quedan asignadas")
    check(plan["stop_count"] == len(PLACES), "el plan tiene las 10 paradas")
    detail = client.get(f"/api/plans/{plan['id']}").json()
    total_km = 0.0
    for route in detail["routes"]:
        km = route["distance_m"] / 1000
        total_km += km
        points = len(route["geometry"] or [])
        print(f"     {route['vehicle_name']}: {len(route['stops'])} paradas, {km:.1f} km, "
              f"{route['start']} a {route['end']}, recorrido de {points} puntos")
        check(points > 50, f"{route['vehicle_name']} tiene recorrido por calles")
    check(30 <= total_km <= 160, f"el total del plan ({total_km:.1f} km) es razonable")
    return {
        "motor": plan.get("engine"),
        "plan_km": round(total_km, 1),
        "plan_segundos": round(plan_s, 1),
        "rutas": len(detail["routes"]),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--api", default="http://localhost:8000")
    parser.add_argument("--osrm", default="http://localhost:5000")
    args = parser.parse_args()
    summary = {"osrm": check_osrm(args.osrm), "plan": check_plan(args.api)}
    summary["problemas"] = problems
    print(json.dumps(summary, ensure_ascii=False))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
