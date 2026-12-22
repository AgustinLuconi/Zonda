import type { Map as MapLibreMap } from 'maplibre-gl'

declare global {
  interface Window {
    __zondaMaps?: Record<string, MapLibreMap>
  }
}

/**
 * Solo en la compilación de las pruebas con navegador (VITE_E2E=true): deja el mapa a mano
 * para que la prueba pueda preguntar qué puntos y rutas dibujó. En producción no hace nada.
 */
export function exposeMapForTests(name: string, map: MapLibreMap | null): void {
  if (import.meta.env.VITE_E2E !== 'true') return
  const maps = (window.__zondaMaps ??= {})
  if (map) maps[name] = map
  else delete maps[name]
}
