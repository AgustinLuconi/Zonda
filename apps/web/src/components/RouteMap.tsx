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
import type { PreviewDepot } from '../lib/api'
import { exposeMapForTests } from '../lib/e2e'
import type { RouteProps, StopProps } from '../lib/geojson'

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
}

export function RouteMap({ depots, routes, stops, fitKey, describeStop }: Props) {
  const container = useRef<HTMLDivElement>(null)
  const map = useRef<MapLibreMap | null>(null)
  const markers = useRef<Marker[]>([])
  const fitted = useRef<string | undefined>(undefined)
  const latest = useRef({ depots, routes, stops, fitKey, describeStop })

  useEffect(() => {
    latest.current = { depots, routes, stops, fitKey, describeStop }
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
      const { routes: r, stops: s } = latest.current
      instance.addSource('routes', { type: 'geojson', data: r })
      instance.addSource('stops', { type: 'geojson', data: s })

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
      instance.remove()
      map.current = null
      exposeMapForTests('routes', null)
    }
  }, [])

  // Rutas, paradas, depósitos y encuadre.
  useEffect(() => {
    const instance = map.current
    if (!instance) return
    const update = () => {
      instance.getSource<GeoJSONSource>('routes')?.setData(routes)
      instance.getSource<GeoJSONSource>('stops')?.setData(stops)

      markers.current.forEach((m) => m.remove())
      markers.current = depots.map((d) =>
        new Marker({ color: '#1f2937' })
          .setLngLat([d.location.lon, d.location.lat])
          .setPopup(new Popup({ offset: 24 }).setText(d.name))
          .addTo(instance),
      )

      if (fitKey !== undefined && fitted.current !== fitKey) {
        const bounds = new LngLatBounds()
        depots.forEach((d) => bounds.extend([d.location.lon, d.location.lat]))
        stops.features.forEach((f) => bounds.extend(f.geometry.coordinates as [number, number]))
        if (!bounds.isEmpty()) instance.fitBounds(bounds, { padding: 48, maxZoom: 15, duration: 0 })
        fitted.current = fitKey
      }
    }
    if (instance.isStyleLoaded()) update()
    else instance.once('load', update)
  }, [depots, routes, stops, fitKey])

  return <div ref={container} className="h-full w-full" aria-label="Mapa de rutas" />
}
