#!/usr/bin/env bash
# Prepara los datos de OSRM para el Gran Mendoza a partir de OpenStreetMap.
#
# Descarga el extracto de Argentina de Geofabrik, recorta el área del Gran Mendoza con osmium
# (así el preprocesado usa poca memoria) y corre osrm-extract, osrm-partition y osrm-customize.
# Requiere Docker. Los archivos quedan en infra/osrm/data (ignorado por git).
set -euo pipefail

cd "$(dirname "$0")"
mkdir -p data
cd data

# Las imágenes oficiales de OSRM ahora se publican en GitHub (ghcr.io), no en Docker Hub.
OSRM_IMAGE="${OSRM_IMAGE:-ghcr.io/project-osrm/osrm-backend:v26.9.0-debian}"
OSMIUM_IMAGE="${OSMIUM_IMAGE:-stefda/osmium-tool}"
# Rectángulo oeste,sur,este,norte del Gran Mendoza (con margen).
BBOX="${BBOX:--69.05,-33.15,-68.60,-32.75}"

if [ ! -f argentina-latest.osm.pbf ]; then
  curl -fL -o argentina-latest.osm.pbf https://download.geofabrik.de/south-america/argentina-latest.osm.pbf
fi

# Con osmium instalado (apt install osmium-tool) se usa ese; si no, la imagen de Docker.
if command -v osmium >/dev/null 2>&1; then
  osmium extract --strategy simple -b "$BBOX" argentina-latest.osm.pbf -o mendoza.osm.pbf --overwrite
else
  docker run --rm -v "$PWD:/data" "$OSMIUM_IMAGE" \
    osmium extract --strategy simple -b "$BBOX" /data/argentina-latest.osm.pbf -o /data/mendoza.osm.pbf --overwrite
fi

docker run --rm -v "$PWD:/data" "$OSRM_IMAGE" osrm-extract -p /opt/car.lua /data/mendoza.osm.pbf
docker run --rm -v "$PWD:/data" "$OSRM_IMAGE" osrm-partition /data/mendoza.osrm
docker run --rm -v "$PWD:/data" "$OSRM_IMAGE" osrm-customize /data/mendoza.osrm

echo "Listo. Levantá el ruteo con: docker compose --profile routing up -d"
