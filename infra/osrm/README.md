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

Con `ZONDA_MATRIX_PROVIDER=osrm`, al armar o ajustar un plan la API también le pide a OSRM el
recorrido por calles de cada ruta y lo guarda, así el mapa del panel y el del chofer lo dibujan.
Si OSRM no responde, el plan se guarda igual y el mapa une las paradas en línea recta.

El extracto de Argentina pesa unos 420 MB, pero se recorta al Gran Mendoza antes de procesarlo,
así que el preprocesado entra en una máquina común. Para otra ciudad, cambiá `BBOX`. Si tenés
`osmium` instalado (`apt install osmium-tool`) se usa ese; si no, una imagen de Docker. Las
imágenes oficiales de OSRM están en `ghcr.io/project-osrm/osrm-backend`.

## Prueba con el mapa real

El workflow **Calles reales** de GitHub prepara el mapa, levanta OSRM y VROOM y arma un plan por
la API con 10 lugares conocidos del Gran Mendoza (`check_routing.py`). Corre cuando cambia el
ruteo, una vez por mes o a mano desde la pestaña Actions. Resultado del 23/12/2026:

- Plaza Independencia → aeropuerto: 10,2 km por calle y 16 minutos (8,1 km en línea recta).
- En los 90 pares, la distancia por calle da entre 1,1 y 2 veces la línea recta (1,4 en promedio).
- Un plan de 10 paradas con VROOM sale en 0,2 segundos, con el recorrido por calles.

## Memoria y disco

Medido en el mismo workflow:

| Qué | Cuánto |
| --- | --- |
| Descarga del mapa de Argentina | 420 MB (se puede borrar después de preparar) |
| Recorte del Gran Mendoza | 4 MB |
| Archivos de OSRM | 49 MB |
| Preparar el mapa | 81 segundos, con un pico de 1,9 GB de memoria (el recorte) |
| OSRM en marcha | unos 40 MB de memoria |
| VROOM en marcha | unos 40 MB de memoria en reposo |

Zonda entero (base, API, proceso de segundo plano, Caddy, OSRM y VROOM) entra en un servidor de
2 GB de memoria. Para preparar el mapa en ese mismo servidor conviene tener 4 GB, o sumar 2 GB
de swap; si no, se puede preparar en otra máquina y copiar la carpeta `data`.
