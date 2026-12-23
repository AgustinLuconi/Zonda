# PostgreSQL 16 con PostGIS, armado desde la imagen oficial de PostgreSQL. A diferencia de
# postgis/postgis, que solo se publica para procesadores x86, esta anda también en servidores
# ARM como los gratuitos de Oracle Cloud.
FROM postgres:16-bookworm
RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql-16-postgis-3 \
    && rm -rf /var/lib/apt/lists/*
