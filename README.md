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
docker compose exec api zonda create-admin --email vos@empresa.com --name "Tu Nombre"
cd apps/web && npm install && npm run dev   # panel en http://localhost:5173
```

Sin Docker para la API: `cd apps/api && uv sync && uv run alembic upgrade head && uv run uvicorn zonda.main:app --reload`.

Para usar calles reales y el optimizador VROOM, seguí [infra/osrm/README.md](infra/osrm/README.md).
Con la demo de 24 envíos, VROOM recorre unos 81 km contra 114 km del optimizador simple.

## API

| Método | Ruta | Qué hace |
| --- | --- | --- |
| GET | `/health` | Estado y motores en uso |
| POST | `/api/auth/login` | Login con email y contraseña, devuelve un token |
| GET | `/api/auth/me` | Usuario de la sesión |
| GET, POST, PATCH | `/api/users` | Usuarios y roles (solo administradores) |
| GET, POST | `/api/depots` | Depósitos |
| GET, POST | `/api/vehicles` | Vehículos (capacidad, jornada, habilidades) |
| GET, POST | `/api/shipments` | Envíos (ubicación, peso, ventana horaria) |
| POST | `/api/shipments/import` | Carga envíos desde un CSV (`dry_run=true` solo valida) |
| GET | `/api/shipments/import/template` | Planilla CSV de ejemplo |
| PUT | `/api/shipments/{id}/location` | Corrige la ubicación de un envío |
| POST | `/api/geocode` | Busca una dirección y devuelve sus coordenadas |
| POST | `/api/plans/preview` | Planifica con datos enviados en el pedido, sin guardar |
| POST | `/api/plans` | Planifica con los vehículos y envíos pendientes guardados |

## Roles

| Rol | Puede |
| --- | --- |
| Administrador | Todo: usuarios, depósitos, vehículos, envíos y planificación |
| Despachante | Ver la flota, cargar envíos y planificar rutas |
| Chofer | Por ahora solo ingresar; su vista con las paradas del día es el próximo paso |

El login usa JWT con contraseñas guardadas con Argon2. El rol se lee de la base en cada pedido,
así que si un administrador desactiva a alguien o le cambia el rol, vale al instante.

## Carga de envíos por CSV

En el panel, **Envíos → Subir CSV**. Primero se valida el archivo y se muestran los errores por fila;
si está todo bien, se confirma la carga. Si alguna fila tiene un error no se guarda ninguna.

Columnas (en cualquier orden, sin importar mayúsculas ni tildes):

| Columna | Obligatoria | Ejemplo |
| --- | --- | --- |
| `referencia` | Sí | `ENV-001` |
| `destinatario` | Sí | `María Gómez` |
| `direccion` | Sí | `San Martín 1200, Godoy Cruz` (calle, altura y departamento) |
| `provincia` | No | `Mendoza` (ayuda a ubicar la dirección) |
| `lat`, `lon` | No | `-32,8895` y `-68,8458` |
| `peso_kg` | No | `3,5` |
| `servicio_min` | No | `5` (minutos en la parada) |
| `desde`, `hasta` | No, pero van juntas | `09:00` y `13:00` |
| `prioridad` | No | `0` a `100` |
| `habilidades` | No | `refrigerado` (varias separadas con `\|`) |

Acepta separador `;` o `,`, decimales con coma o punto, y archivos guardados por Excel
(UTF-8 o Windows-1252). Hasta 5000 envíos y 2 MB por archivo.

## Ubicación de las direcciones

Si un envío no trae `lat` y `lon`, Zonda lo ubica a partir de la dirección con
[Georef](https://www.argentina.gob.ar/georef/normalizacion-de-direcciones), el servicio gratuito
del Estado argentino para normalizar direcciones. Las coordenadas que da son aproximadas, así que
esos envíos aparecen en ámbar y con la marca "aproximada".

Para que la ubique bien, la dirección tiene que llevar el departamento después de una coma
(`Belgrano 450, Godoy Cruz`; `Mendoza` o `Capital` para la ciudad). En Mendoza muchas calles se
repiten de un departamento a otro, así que sin departamento Zonda no adivina y marca el error.
Tampoco ubica una esquina ("San Martín y Colón") cuando hay más de un cruce posible, ni una calle
que no existe: en esos casos pide la altura o que se carguen `lat` y `lon`. En **Envíos**, al elegir uno se puede
arrastrar su punto en el mapa para corregirlo; queda guardado como ubicación manual.

El mapa es [MapLibre](https://maplibre.org) con mapas de [OpenFreeMap](https://openfreemap.org):
libre, sin clave y sin costo. La geocodificación está detrás de una interfaz (`Geocoder`), así que
se puede sumar otro proveedor más adelante.

## Hoja de ruta

- [x] Base: modelos, migraciones, planificación con VROOM/OSRM, mapa con demo, CI
- [x] Login con roles (administrador, despachante, chofer) con JWT
- [x] Carga de envíos por CSV
- [x] Geocodificación de direcciones con Georef y ajuste de la ubicación en el mapa
- [ ] Guardar planes, rutas y paradas; ajuste manual y recálculo
- [ ] Optimización en segundo plano (Redis + cola de trabajos) y avisos por WebSocket
- [ ] Vista del chofer: paradas, navegación y prueba de entrega con foto
- [ ] Geometría de rutas por calles en el mapa
- [ ] App del chofer en Flutter con GPS en vivo
