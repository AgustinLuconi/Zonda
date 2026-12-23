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
docker compose up -d db api worker   # PostGIS, API en http://localhost:8000/docs y el proceso de segundo plano
docker compose exec api zonda create-admin --email vos@empresa.com --name "Tu Nombre"
cd apps/web && npm install && npm run dev   # panel en http://localhost:5173
```

Sin Docker para la API: `cd apps/api && uv sync && uv run alembic upgrade head && uv run uvicorn zonda.main:app --reload`,
y en otra terminal `uv run zonda worker` para que se calculen los planes que arma el panel.

Para usar calles reales y el optimizador VROOM, seguí [infra/osrm/README.md](infra/osrm/README.md).
Con OSRM activo, el mapa dibuja cada ruta por las calles; sin OSRM une las paradas en línea recta.
Con la demo de 24 envíos, VROOM recorre unos 81 km contra 114 km del optimizador simple.

## Producción

[docs/produccion.md](docs/produccion.md) explica cómo instalarlo en un servidor con
`docker-compose.prod.yml`: panel y API detrás de Caddy con HTTPS automático, claves propias, la
base cerrada a internet, OSRM y VROOM con el mapa de Mendoza, y copias de seguridad diarias de la
base y de las fotos. `docker-compose.yml` queda para desarrollo. La guía también explica cómo
publicarla gratis en un servidor ARM de Oracle Cloud.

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
| GET, POST | `/api/plans` | Planes guardados; POST arma uno con los vehículos y envíos pendientes |
| GET, DELETE | `/api/plans/{id}` | Un plan con sus rutas y paradas; DELETE descarta un borrador |
| PUT | `/api/plans/{id}/routes` | Ajuste manual de un borrador: rutas en orden; recalcula horarios |
| POST | `/api/plans/{id}/reoptimize` | Vuelve a optimizar un borrador con sus mismos envíos |
| PUT | `/api/vehicles/{id}/driver` | Asigna el chofer de un vehículo (solo administradores) |
| GET | `/api/driver/route` | El chofer: su ruta confirmada del día con las paradas en orden |
| POST | `/api/driver/stops/{id}/delivered`, `/failed`, `/reset` | El chofer marca cada parada; al entregar puede mandar foto, firma y quién recibió. Acepta `completed_at` para marcas hechas sin señal |
| POST | `/api/driver/location` | El teléfono del chofer manda su posición; se guarda la última de su vehículo |
| GET | `/api/tracking/positions` | El despacho: última posición de cada vehículo |
| GET | `/api/plans/{id}/stops/{stop_id}/photo`, `/signature` | Foto o firma de una entrega, para el despacho |
| POST | `/api/plan-jobs` | Deja en la cola armar un plan o re-optimizar un borrador; responde enseguida |
| GET | `/api/plan-jobs/{id}` | Estado de ese cálculo: en cola, calculando, listo (con el plan) o con error |
| POST | `/api/plans/{id}/confirm` | Confirma el plan: sus envíos pasan a "planificado" |
| POST | `/api/plans/{id}/cancel` | Anula un plan confirmado: sus envíos vuelven a "pendiente" |

## Planes de reparto

En **Flota** se cargan los depósitos y los vehículos (solo un administrador). En **Planes**,
**Armar plan** reparte los envíos pendientes entre los vehículos y guarda el resultado como
borrador: rutas, paradas en orden, horario estimado de llegada y envíos que no entraron. El
borrador se puede revisar en el mapa, ajustar a mano (subir o bajar una parada, pasarla a otro
vehículo o dejarla sin asignar) y confirmar o descartar. Con cada cambio se recalculan horarios,
cargas y distancias sin volver a optimizar, y la ruta avisa si se pasa de capacidad, si llega
tarde a una parada o si vuelve después del fin de la jornada. **Optimizar de nuevo** reparte
otra vez los envíos del borrador entre todos los vehículos. Al confirmarlo, sus envíos pasan
a "planificado" y ya no entran en otro plan; si se anula, vuelven a "pendiente".

## Cálculo en segundo plano

Con muchos envíos, optimizar puede tardar. Por eso el panel no calcula en el momento: deja el
pedido en una cola (la tabla `plan_jobs` de PostgreSQL, sin Redis) y un proceso aparte,
`zonda worker`, lo calcula. El panel consulta cada segundo y abre el plan cuando está listo;
mientras tanto se puede seguir usando. Pueden correr varios procesos a la vez: cada uno toma un
pedido distinto. Si uno se corta a mitad de un cálculo, el siguiente que arranque marca ese
pedido como interrumpido. `POST /api/plans` y `POST /api/plans/{id}/reoptimize` siguen
calculando en el momento, para integraciones con pocos envíos.

## Vista del chofer

Un administrador crea al chofer en **Usuarios** (rol Chofer) y en **Flota** le asigna su
vehículo. Cuando el chofer entra, ve la ruta confirmada de ese día para su vehículo: las paradas
en orden con la hora estimada, el horario en que recibe cada cliente, un botón **Cómo llegar**
que abre la navegación en Google Maps, y los botones **Entregado** y **No se pudo entregar** (con
el motivo). Al marcar **Entregado** puede anotar quién recibió, sacar una foto con la cámara del
teléfono y pedir la firma en pantalla; las tres cosas son opcionales. La foto se achica en el
teléfono antes de subirla. Lo que marca cambia el estado del envío en el panel, donde el despacho
ve la prueba de entrega de cada parada, y se puede deshacer (deshacer borra la foto y la firma).

Las fotos y firmas se guardan en la carpeta `ZONDA_MEDIA_DIR` del servidor (en Docker, el volumen
`media`). Solo se aceptan imágenes JPEG, PNG o WebP, de hasta `ZONDA_MAX_PHOTO_MB` MB. Un plan con
paradas ya marcadas no se puede anular.

## App del chofer (Flutter)

Está en `apps/driver`. El chofer entra con su usuario y ve la ruta confirmada del día con el
mapa. En cada parada puede abrir Google Maps o Waze, marcar entregado (quién recibió, foto con la
cámara y firma en la pantalla) o no entregado con el motivo, y deshacer una marca.

- **Sin señal:** cada marca se guarda primero en el teléfono, con su foto y su firma, y se ve al
  instante. Se manda en orden cuando vuelve la señal (reintenta cada 30 segundos y al
  actualizar), con la hora en que se hizo. La última ruta bajada se puede ver sin señal.
- **Ubicación en vivo:** mientras la ruta está abierta, la app manda la posición como mucho cada
  30 segundos. En el panel, un plan confirmado muestra cada vehículo en el mapa; si la posición
  tiene más de 10 minutos, se ve apagada.
- **Servidor:** la dirección se elige en el login con "Cambiar servidor". En el emulador de
  Android, `http://10.0.2.2:8000` es la API que corre en la computadora.

Para probarla en un teléfono Android, cada corrida del CI deja el APK `app-chofer-apk` en la
pestaña Actions de GitHub. Para correrla en tu computadora:

```bash
cd apps/driver
flutter create --platforms=android,ios --org com.zonda --project-name zonda_chofer .  # una vez
flutter run
```

`flutter create` completa los archivos de Android e iOS sin pisar el manifiesto de Android, que
ya trae los permisos de ubicación. En iOS hay que agregar a `ios/Runner/Info.plist` los textos
`NSLocationWhenInUseUsageDescription` y `NSCameraUsageDescription`. El mapa usa las teselas de
OpenStreetMap, que alcanzan para probar; para muchos choferes conviene un proveedor de teselas
propio o pago.

Queda para después: ubicación con la app cerrada, avisos al chofer cuando cambia su ruta,
contacto con el cliente y publicar en las tiendas.

## Pruebas

- API: `cd apps/api && uv run pytest` (con `ZONDA_TEST_DATABASE_URL` corre también contra PostGIS).
- Web: `cd apps/web && npm test`.
- Con navegador: el CI levanta la base, la API y la web, y con Playwright carga un CSV, revisa
  que el mapa dibuje los puntos, arrastra uno y comprueba que se guarde, y arma y confirma un
  plan. Las capturas quedan en el artefacto `capturas-navegador` de cada corrida. Para
  correrlas a mano: `npx playwright install chromium`, la API en el puerto 8000, la web con
  `VITE_E2E=true npm run build && npx vite preview`, y `E2E_PASSWORD=... npm run test:e2e`.

## Roles

| Rol | Puede |
| --- | --- |
| Administrador | Todo: usuarios, depósitos, vehículos, envíos y planificación |
| Despachante | Ver la flota, cargar envíos y planificar rutas |
| Chofer | Ve su ruta confirmada del día, marca cada parada y manda su ubicación (en la web o en la app) |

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
- [x] Guardar planes, rutas y paradas; confirmar y anular
- [x] Ajuste manual de un plan (mover paradas entre rutas) y recálculo
- [x] Optimización en segundo plano (cola en PostgreSQL y proceso aparte) con aviso al terminar
- [x] Vista del chofer: paradas del día, navegación y entregado o no entregado
- [x] Prueba de entrega con foto, firma y quién recibió
- [x] Geometría de rutas por calles en el mapa (con OSRM)
- [x] App del chofer en Flutter con ubicación en vivo y trabajo sin señal
- [ ] Ubicación con la app cerrada, avisos al chofer y publicación en las tiendas
