# Zonda

**Zonda** planifica y optimiza las rutas de reparto de última milla: recibe los envíos del día,
los reparte entre los vehículos respetando capacidad, horarios de entrega y jornada del chofer, y
ordena las paradas para recorrer la menor distancia posible.

Está pensado para empresas de envíos, distribuidoras o comercios con reparto propio, estilo
Andreani u OCA, empezando por el Gran Mendoza.

## Stack

| Capa | Tecnología |
| --- | --- |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS, TanStack Query, MapLibre GL + OpenFreeMap |
| Backend | Python 3.13, FastAPI, SQLAlchemy 2, Alembic, Pydantic |
| Base de datos | PostgreSQL 16 + PostGIS |
| Ruteo | OSRM (calles de OpenStreetMap) o matriz aproximada para desarrollo |
| Optimización | VROOM (capacidad, ventanas horarias, habilidades) o un optimizador simple para desarrollo |
| Infra | Docker Compose, GitHub Actions |

## Arquitectura

```
apps/
  api/   FastAPI con Clean Architecture
         domain → application → infrastructure (OSRM, VROOM, PostGIS) → api (HTTP)
  web/   Panel de planificación con mapa
infra/
  osrm/  Script para preparar el mapa de Mendoza para OSRM
```

El motor de ruteo y el optimizador están detrás de interfaces propias (`TravelMatrixProvider` y
`RouteOptimizer`), así se puede cambiar OSRM por openrouteservice o Mapbox, o VROOM por OR-Tools,
sin tocar el resto.

## Cómo levantarlo

```bash
cp .env.example .env
docker compose up -d db api      # PostGIS + API en http://localhost:8000/docs
cd apps/web && npm install && npm run dev   # panel en http://localhost:5173
```

Sin Docker para la API: `cd apps/api && uv sync && uv run alembic upgrade head && uv run uvicorn zonda.main:app --reload`.

Para usar calles reales y el optimizador VROOM, seguí [infra/osrm/README.md](infra/osrm/README.md).
Con la demo de 24 envíos, VROOM recorre unos 81 km contra 114 km del optimizador simple.

## API

| Método | Ruta | Qué hace |
| --- | --- | --- |
| GET | `/health` | Estado y motores en uso |
| GET, POST | `/api/depots` | Depósitos |
| GET, POST | `/api/vehicles` | Vehículos (capacidad, jornada, habilidades) |
| GET, POST | `/api/shipments` | Envíos (ubicación, peso, ventana horaria) |
| POST | `/api/plans/preview` | Planifica con datos enviados en el pedido, sin guardar |
| POST | `/api/plans` | Planifica con los vehículos y envíos pendientes guardados |

## Hoja de ruta

- [x] Base: modelos, migraciones, planificación con VROOM/OSRM, mapa con demo, CI
- [ ] Login con roles (administrador, despachante, chofer) con JWT
- [ ] Carga de envíos por CSV y geocodificación con ajuste en el mapa
- [ ] Guardar planes, rutas y paradas; ajuste manual y recálculo
- [ ] Optimización en segundo plano (Redis + cola de trabajos) y avisos por WebSocket
- [ ] Vista del chofer: paradas, navegación y prueba de entrega con foto
- [ ] Geometría de rutas por calles en el mapa
- [ ] App del chofer en Flutter con GPS en vivo
