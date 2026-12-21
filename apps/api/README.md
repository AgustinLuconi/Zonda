# Zonda API

Backend de Zonda en Python con FastAPI, SQLAlchemy 2 y PostgreSQL + PostGIS.

## Estructura

```
src/zonda/
  domain/          Entidades y puertos (sin dependencias externas)
  application/     Casos de uso (planificar rutas)
  infrastructure/
    routing/       Matrices de tiempos y distancias: haversine (aproximada) y OSRM
    optimization/  Optimizadores: greedy (desarrollo) y VROOM
    db/            Tablas, sesión y repositorios
  api/             Esquemas, dependencias y routers HTTP
  main.py          Arma la app
alembic/           Migraciones
tests/             Tests (los marcados `integration` necesitan PostGIS)
```

## Desarrollo

```bash
uv sync
uv run alembic upgrade head          # con la base levantada (docker compose up db)
uv run zonda create-admin --email vos@empresa.com --name "Tu Nombre"   # primer usuario
uv run uvicorn zonda.main:app --reload
uv run pytest                        # tests unitarios
uv run ruff check . && uv run mypy src
```

La documentación interactiva queda en http://localhost:8000/docs.

## Configuración

Variables con prefijo `ZONDA_` (ver `.env.example` en la raíz):

| Variable | Valores | Por defecto |
| --- | --- | --- |
| `ZONDA_DATABASE_URL` | URL de SQLAlchemy | `postgresql+psycopg://zonda:zonda@localhost:5432/zonda` |
| `ZONDA_MATRIX_PROVIDER` | `haversine`, `osrm` | `haversine` |
| `ZONDA_OSRM_URL` | URL de OSRM | `http://localhost:5000` |
| `ZONDA_OPTIMIZER` | `greedy`, `vroom` | `greedy` |
| `ZONDA_VROOM_URL` | URL de vroom-express | `http://localhost:3000` |
| `ZONDA_GEOCODER` | `georef`, `none` | `georef` |
| `ZONDA_GEOREF_URL` | URL de la API de Georef | `https://apis.datos.gob.ar/georef/api/v2.0` |
| `ZONDA_DEFAULT_PROVINCE` | Provincia si la dirección no la dice | `Mendoza` |
| `ZONDA_ENVIRONMENT` | `development`, `test`, `production` | `development` |
| `ZONDA_JWT_SECRET` | Clave para firmar los tokens (32+ caracteres en producción) | clave de desarrollo |
| `ZONDA_ACCESS_TOKEN_MINUTES` | Duración de la sesión | `60` |
