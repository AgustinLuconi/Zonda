# OSRM y VROOM

Zonda calcula los tiempos y distancias entre paradas con **OSRM** (ruteo por calles reales de
OpenStreetMap) y reparte y ordena las paradas con **VROOM**.

Para desarrollar no hace falta ninguno de los dos: por defecto la API usa una matriz aproximada
(distancia en línea recta × 1,3 a 25 km/h) y un optimizador simple.

## Activarlos

```bash
./infra/osrm/prepare.sh                     # una sola vez: descarga y prepara el mapa de Mendoza
docker compose --profile routing up -d      # levanta OSRM (puerto 5000) y VROOM (puerto 3000)
ZONDA_MATRIX_PROVIDER=osrm ZONDA_OPTIMIZER=vroom docker compose up -d api
```

El extracto de Argentina pesa unos cientos de MB, pero se recorta al Gran Mendoza antes de
procesarlo, así que el preprocesado entra en una máquina común. Para otra ciudad, cambiá `BBOX`.
