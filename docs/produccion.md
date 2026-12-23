# Instalar Zonda en un servidor

Esta guía deja Zonda andando en un servidor propio con HTTPS, calles reales de Mendoza (OSRM y
VROOM) y copias de seguridad diarias. Todo corre con Docker y se levanta con un solo comando.

## Qué hace falta

- Un servidor Linux (Ubuntu 24.04 va bien) con acceso por SSH. Memoria y disco: ver
  [Tamaño del servidor](#tamaño-del-servidor).
- Un dominio o subdominio (por ejemplo `zonda.miempresa.com`) con un registro **A** que apunte a
  la IP del servidor.
- Los puertos **80 y 443** abiertos en el firewall del servidor y del proveedor.

Si no querés pagar un servidor, la sección [Gratis en Oracle Cloud](#gratis-en-oracle-cloud)
explica cómo conseguir uno sin costo y prepararlo. Después seguís desde el paso 1.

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

## Gratis en Oracle Cloud

La capa gratuita de Oracle Cloud da, para siempre y en la región que elijas al registrarte, hasta
2 núcleos ARM y 12 GB de memoria, 200 GB de disco y 10 TB de tráfico de salida por mes. Zonda
entera entra ahí, con OSRM y VROOM, sin cambiar nada.

Antes de registrarte, conviene saber esto:

- **Pide tarjeta:** de crédito, o de débito que funcione como crédito (no sirven las prepagas ni
  las virtuales). Es para verificar la identidad: puede hacer una retención temporal que el banco
  devuelve en unos días, pero no cobra mientras la cuenta siga siendo gratuita. No la pases a
  "Pay As You Go", porque ahí sí puede cobrar lo que pase del límite gratis.
- **Una sola cuenta por persona.** Los datos tienen que ser reales, o la pueden suspender.
- **La región no se cambia:** elegí la más cercana (Santiago de Chile, o São Paulo o Vinhedo en
  Brasil). Si al crear el servidor aparece "out of host capacity", no hay lugar en ese momento:
  probá otro dominio de disponibilidad o volvé a intentar más tarde.
- **Máquinas ociosas:** Oracle puede recuperar un servidor gratuito si durante 7 días el uso de
  procesador, de red y de memoria queda por debajo del 20%. Por eso conviene crearlo de 1 núcleo
  y 4 GB: Zonda usa más del 20% de esa memoria. Con 12 GB quedaría por debajo.
- **Uso comercial:** Oracle presenta la capa gratis para aprender, armar y probar, y no dice en
  sus preguntas frecuentes que prohíba usarla en un negocio; lo rige su contrato general.

### Pasos

1. Registrate en https://www.oracle.com/cloud/free/ y elegí la región de origen.
2. En **Compute > Instances > Create instance**: imagen **Ubuntu 24.04** (la versión aarch64),
   forma **VM.Standard.A1.Flex** con **1 OCPU y 4 GB**, disco de arranque de 50 GB, IP pública,
   y subí tu clave SSH pública.
3. Abrí los puertos 80 y 443. En la red de la instancia (**Virtual Cloud Network > Security
   Lists**) agregá reglas de entrada TCP 80 y 443, y UDP 443, desde `0.0.0.0/0`. Además, las
   imágenes de Ubuntu de Oracle traen reglas de firewall que los bloquean; entrá por SSH y corré:

   ```bash
   sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 80 -j ACCEPT
   sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 443 -j ACCEPT
   sudo iptables -I INPUT 6 -p udp --dport 443 -j ACCEPT
   sudo netfilter-persistent save
   ```

4. Si no tenés dominio, podés usar un subdominio gratis de DuckDNS (https://www.duckdns.org)
   apuntando a la IP pública del servidor.
5. Seguí desde el [paso 1](#1-instalar-docker). Todas las imágenes de Zonda andan en ARM: la base
   usa `infra/db/Dockerfile` (PostgreSQL oficial con PostGIS), porque la imagen `postgis/postgis`
   solo existe para x86.

Las copias de seguridad quedan en el mismo servidor; llevalas también a otro lado, como dice
[Copias de seguridad](#copias-de-seguridad).

## Tamaño del servidor

Ver [infra/osrm/README.md](../infra/osrm/README.md) para lo que usa OSRM con el mapa de Mendoza.
