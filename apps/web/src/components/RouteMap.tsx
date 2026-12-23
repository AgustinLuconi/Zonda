import {
  LngLatBounds,
  Map as MapLibreMap,
  Marker,
  NavigationControl,
  Popup,
  type GeoJSONSource,
  type MapLayerMouseEvent,
} from 'maplibre-gl'
import type { FeatureCollection, LineString, Point } from 'geojson'
import { useEffect, useRef } from 'react'
import '../lib/maplibre'
import type { PreviewDepot, VehiclePosition } from '../lib/api'
import { exposeMapForTests } from '../lib/e2e'
import type { RouteProps, StopProps } from '../lib/geojson'
import { isStale, positionAge } from '../lib/tracking'

// Mapa base libre y sin clave: https://openfreemap.org
const MAP_STYLE = 'https://tiles.openfreemap.org/styles/positron'
const MENDOZA: [number, number] = [-68.8458, -32.8895]

interface Props {
  depots: PreviewDepot[]
  routes: FeatureCollection<LineString, RouteProps>
  stops: FeatureCollection<Point, StopProps>
  /** Si cambia, el mapa se vuelve a encuadrar sobre los depósitos y las paradas. */
  fitKey?: string
  /** Texto del globo al tocar una parada; por defecto, el id del envío. */
  describeStop?: (shipmentId: string) => string
  /** Última posición de los vehículos que mandan su ubicación desde la app del chofer. */
  positions?: VehiclePosition[]
}

function vehicleMarker(position: VehiclePosition): HTMLElement {
  const el = document.createElement('div')
  el.className = `rounded-full border-2 border-white px-2 py-0.5 text-xs font-semibold text-white shadow ${
    isStale(position.recorded_at) ? 'bg-stone-400' : 'bg-sky-600'
  }`
  el.textContent = position.vehicle_name
  el.setAttribute('aria-label', `Ubicación de ${position.vehicle_name}`)
  return el
}

export function RouteMap({ depots, routes, stops, fitKey, describeStop, positions = [] }: Props) {
  const container = useRef<HTMLDivElement>(null)
  const map = useRef<MapLibreMap | null>(null)
  const markers = useRef<Marker[]>([])
  const vehicleMarkers = useRef<Marker[]>([])
  const fitted = useRef<string | undefined>(undefined)
  const ready = useRef(false)
  const latest = useRef({ depots, routes, stops, fitKey, describeStop, positions })

  // Vuelca los datos actuales en el mapa. Se llama al terminar de cargar el estilo y cada vez
  // que cambian los datos. No se usa isStyleLoaded(): da false mientras bajan teselas nuevas
  // y el evento "load" no se repite, así que los datos que llegaban en ese momento se perdían.
  const apply = useRef(() => {
    const instance = map.current
    if (!instance || !ready.current) return
    const { depots: d, routes: r, stops: s, fitKey: key, positions: p } = latest.current
    instance.getSource<GeoJSONSource>('routes')?.setData(r)
    instance.getSource<GeoJSONSource>('stops')?.setData(s)

    markers.current.forEach((m) => m.remove())
    markers.current = d.map((depot) =>
      new Marker({ color: '#1f2937' })
        .setLngLat([depot.location.lon, depot.location.lat])
        .setPopup(new Popup({ offset: 24 }).setText(depot.name))
        .addTo(instance),
    )

    vehicleMarkers.current.forEach((m) => m.remove())
    vehicleMarkers.current = p.map((position) => {
      const who = position.driver_name ? ` · ${position.driver_name}` : ''
      return new Marker({ element: vehicleMarker(position) })
        .setLngLat([position.location.lon, position.location.lat])
        .setPopup(
          new Popup({ offset: 16 }).setText(
            `${position.vehicle_name}${who} · ${positionAge(position.recorded_at)}`,
          ),
        )
        .addTo(instance)
    })

    if (key !== undefined && fitted.current !== key) {
      const bounds = new LngLatBounds()
      d.forEach((depot) => bounds.extend([depot.location.lon, depot.location.lat]))
      s.features.forEach((f) => bounds.extend(f.geometry.coordinates as [number, number]))
      if (!bounds.isEmpty()) instance.fitBounds(bounds, { padding: 48, maxZoom: 15, duration: 0 })
      fitted.current = key
    }
  })

  useEffect(() => {
    latest.current = { depots, routes, stops, fitKey, describeStop, positions }
  })

  useEffect(() => {
    if (!container.current) return
    const first = latest.current.depots[0]
    const instance = new MapLibreMap({
      container: container.current,
      style: MAP_STYLE,
      center: first ? [first.location.lon, first.location.lat] : MENDOZA,
      zoom: 11.5,
    })
    instance.addControl(new NavigationControl({ showCompass: false }), 'top-right')

    instance.on('load', () => {
      instance.addSource('routes', { type: 'geojson', data: latest.current.routes })
      instance.addSource('stops', { type: 'geojson', data: latest.current.stops })

      instance.addLayer({
        id: 'routes',
        type: 'line',
        source: 'routes',
        layout: { 'line-join': 'round', 'line-cap': 'round' },
        paint: { 'line-color': ['get', 'color'], 'line-width': 3.5, 'line-opacity': 0.85 },
      })
      instance.addLayer({
        id: 'stops',
        type: 'circle',
        source: 'stops',
        paint: {
          'circle-radius': ['case', ['get', 'assigned'], 9, 6],
          'circle-color': ['get', 'color'],
          'circle-stroke-color': '#ffffff',
          'circle-stroke-width': 2,
        },
      })
      instance.addLayer({
        id: 'stop-labels',
        type: 'symbol',
        source: 'stops',
        layout: { 'text-field': ['get', 'label'], 'text-size': 11, 'text-font': ['Noto Sans Bold'] },
        paint: { 'text-color': '#ffffff' },
      })
      ready.current = true
      apply.current()
    })

    instance.on('click', 'stops', (event: MapLayerMouseEvent) => {
      const id = event.features?.[0]?.properties?.shipment_id as string | undefined
      if (!id) return
      const text = latest.current.describeStop?.(id) ?? id
      new Popup().setLngLat(event.lngLat).setText(text).addTo(instance)
    })

    map.current = instance
    exposeMapForTests('routes', instance)
    return () => {
      markers.current.forEach((m) => m.remove())
      markers.current = []
      vehicleMarkers.current.forEach((m) => m.remove())
      vehicleMarkers.current = []
      instance.remove()
      map.current = null
      ready.current = false
      exposeMapForTests('routes', null)
    }
  }, [])

  // Rutas, paradas, depósitos y encuadre.
  useEffect(() => {
    apply.current()
  }, [depots, routes, stops, fitKey, positions])

  return <div ref={container} className="h-full w-full" aria-label="Mapa de rutas" />
}
