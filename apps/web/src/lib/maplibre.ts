import { setWorkerUrl } from 'maplibre-gl'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'

// MapLibre busca su worker al lado de su propio archivo. Al compilar, Vite mete MapLibre
// dentro del bundle y el worker no se copia, así que el mapa no cargaba en producción.
// Con "?url" Vite copia el worker a dist/assets y le decimos a MapLibre dónde está.
setWorkerUrl(workerUrl)
