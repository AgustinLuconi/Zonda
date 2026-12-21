import {
  Map as MapLibreMap,
  Marker,
  NavigationControl,
  Popup,
  type GeoJSONSource,
  type MapLayerMouseEvent,
} from 'maplibre-gl'
import { useEffect, useRef } from 'react'
import type { Plan, PreviewDepot, PreviewShipment } from '../lib/api'
import { routeLines, stopPoints } from '../lib/geojson'

// Mapa base libre y sin clave: https://openfreemap.org
const MAP_STYLE = 'https://tiles.openfreemap.org/styles/positron'

interface Props {
  depot: PreviewDepot
  shipments: PreviewShipment[]
  plan: Plan | null
}

export function RouteMap({ depot, shipments, plan }: Props) {
  const container = useRef<HTMLDivElement>(null)
  const map = useRef<MapLibreMap | null>(null)
  const latest = useRef({ depot, shipments, plan })

  useEffect(() => {
    latest.current = { depot, shipments, plan }
  })

  useEffect(() => {
    if (!container.current) return
    const instance = new MapLibreMap({
      container: container.current,
      style: MAP_STYLE,
      center: [depot.location.lon, depot.location.lat],
      zoom: 11.5,
    })
    instance.addControl(new NavigationControl({ showCompass: false }), 'top-right')

    instance.on('load', () => {
      const { depot: d, shipments: s, plan: p } = latest.current
      instance.addSource('routes', {
        type: 'geojson',
        data: p ? routeLines(p, d) : { type: 'FeatureCollection', features: [] },
      })
      instance.addSource('stops', { type: 'geojson', data: stopPoints(s, p) })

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

      new Marker({ color: '#1f2937' })
        .setLngLat([d.location.lon, d.location.lat])
        .setPopup(new Popup({ offset: 24 }).setText(d.name))
        .addTo(instance)
    })

    instance.on('click', 'stops', (event: MapLayerMouseEvent) => {
      const id = event.features?.[0]?.properties?.shipment_id as string | undefined
      if (!id) return
      new Popup().setLngLat(event.lngLat).setText(id).addTo(instance)
    })

    map.current = instance
    return () => {
      instance.remove()
      map.current = null
    }
    // El mapa se crea una sola vez; los datos se actualizan en el efecto de abajo.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    const instance = map.current
    if (!instance?.isStyleLoaded()) return
    const routes = instance.getSource<GeoJSONSource>('routes')
    const stops = instance.getSource<GeoJSONSource>('stops')
    routes?.setData(plan ? routeLines(plan, depot) : { type: 'FeatureCollection', features: [] })
    stops?.setData(stopPoints(shipments, plan))
  }, [depot, shipments, plan])

  return <div ref={container} className="h-full w-full" aria-label="Mapa de rutas" />
}
