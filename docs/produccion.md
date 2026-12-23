# Instalar Zonda en un servidor

Esta guía deja Zonda andando en un servidor propio con HTTPS, calles reales de Mendoza (OSRM y
VROOM) y copias de seguridad diarias. Todo corre con Docker y se levanta con un solo comando.

## Qué hace falta

- Un servidor Linux (Ubuntu 24.04 va bien) con acceso por SSH. Memoria y disco: ver
  [Tamaño del servidor](#tamaño-del-servidor).
- Un dominio o subdominio (por ejemplo `zonda.miempresa.com`) con un registro **A** que apunte a
  la IP del servidor.
- Los puertos **80 y 443** abiertos en el firewall del servidor y del proveedor.

## 1. Instalar Docker

```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker "$USER"   # después salí y volvé a entrar por SSH
```

## 2. Bajar Zonda y completar la configuración

```bash
git clone https://github.com/AgustinLuconi/Zonda.git zonda
cd zonda
cp .env.prod.example .env.prod
openssl rand -hex 32   # corrélo dos veces: una clave para la base y otra para los logins
nano .env.prod
```

En `.env.prod` completá `ZONDA_DOMAIN` con tu dominio (sin `https://`) y pegá las dos claves en
`POSTGRES_PASSWORD` y `ZONDA_JWT_SECRET`. Ese archivo no se sube a git; guardá una copia de las
claves en un lugar seguro.

## 3. Preparar el mapa de Mendoza (una vez)

```bash
./infra/osrm/prepare.sh
```

Baja el mapa de Argentina de OpenStreetMap, recorta el Gran Mendoza y lo prepara para OSRM. Tarda
unos minutos. Si querés arrancar sin calles reales, poné `ZONDA_MATRIX_PROVIDER=haversine` y
`ZONDA_OPTIMIZER=greedy` en `.env.prod` y salteá este paso.

## 4. Levantar todo

```bash
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build
```

Caddy saca solo el certificado HTTPS la primera vez que entrás al dominio (puede tardar un
minuto). Para ver que todo esté bien:

```bash
docker compose -f docker-compose.prod.yml --env-file .env.prod ps
curl https://zonda.miempresa.com/health
```

## 5. Crear el primer administrador

```bash
docker compose -f docker-compose.prod.yml --env-file .env.prod exec api \
  zonda create-admin --email tu@email.com --name "Tu Nombre"
```

Te pide la contraseña. Después entrá a `https://zonda.miempresa.com` y cargá depósitos,
vehículos, choferes y envíos. En la app del chofer, en "Cambiar servidor", va
`https://zonda.miempresa.com`.

## Qué queda andando

| Servicio | Para qué |
| --- | --- |
| `web` | Caddy: el panel, HTTPS y el paso de `/api` a la API. Es lo único abierto a internet |
| `api` | La API. Aplica las migraciones de la base al arrancar |
| `worker` | Calcula los planes en segundo plano |
| `db` | PostgreSQL con PostGIS. No queda abierta afuera |
| `osrm`, `vroom` | Tiempos por calles reales y optimización de las rutas |
| `backup` | Copia diaria de la base y de las fotos y firmas en `./backups` |

Otras protecciones: después de 5 logins fallidos seguidos con el mismo email o desde la misma IP,
se bloquea 15 minutos; la documentación interactiva de la API no se publica; la API no arranca
si la clave de los logins es corta o si la base usa la clave de desarrollo.

## Copias de seguridad

El servicio `backup` hace una copia al arrancar y después una por día: la base
(`zonda-AAAA-MM-DD_HHMM.dump`) y las fotos y firmas (`fotos-...tar.gz`), en la carpeta
`backups/`. Guarda 14 días (`BACKUP_KEEP_DAYS`).

Las copias quedan en el mismo servidor, así que **llevalas también a otro lado**: por ejemplo, con
`rclone` a Google Drive o con `scp` a otra máquina, todos los días.

Para hacer una copia en el momento:

```bash
docker compose -f docker-compose.prod.yml --env-file .env.prod exec backup /bin/sh /backup.sh ahora
```

Para volver a una copia (borra los datos actuales):

```bash
dc="docker compose -f docker-compose.prod.yml --env-file .env.prod"
$dc stop api worker
$dc exec -T db pg_restore --clean --if-exists -U zonda -d zonda < backups/zonda-AAAA-MM-DD_HHMM.dump
docker run --rm -v zonda_media:/media -v "$PWD/backups:/backups" alpine \
  tar -xzf /backups/fotos-AAAA-MM-DD_HHMM.tar.gz -C /media
$dc start api worker
```

## Actualizar a una versión nueva

```bash
git pull
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build
```

La API aplica sola las migraciones nuevas. Antes de actualizar conviene hacer una copia en el
momento.

## Actualizar el mapa

OpenStreetMap cambia con calles nuevas. Cada tanto (por ejemplo, una vez por mes):

```bash
rm infra/osrm/data/argentina-latest.osm.pbf
./infra/osrm/prepare.sh
docker compose -f docker-compose.prod.yml --env-file .env.prod restart osrm vroom
```

## Tamaño del servidor

Ver [infra/osrm/README.md](../infra/osrm/README.md) para lo que usa OSRM con el mapa de Mendoza.
