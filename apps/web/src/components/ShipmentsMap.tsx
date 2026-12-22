import {
  LngLatBounds,
  Map as MapLibreMap,
  Marker,
  NavigationControl,
  type GeoJSONSource,
  type MapLayerMouseEvent,
} from 'maplibre-gl'
import { useEffect, useRef } from 'react'
import '../lib/maplibre'
import type { LatLon, Shipment } from '../lib/api'
import { exposeMapForTests } from '../lib/e2e'
import { shipmentPoints } from '../lib/geojson'

const MAP_STYLE = 'https://tiles.openfreemap.org/styles/positron'
const MENDOZA: [number, number] = [-68.8458, -32.8895]

interface Props {
  shipments: Shipment[]
  selectedId: string | null
  onSelect: (id: string) => void
  onMove: (id: string, location: LatLon) => void
}

/** Mapa de envíos. El envío elegido se puede arrastrar para corregir su ubicación. */
export function ShipmentsMap({ shipments, selectedId, onSelect, onMove }: Props) {
  const container = useRef<HTMLDivElement>(null)
  const map = useRef<MapLibreMap | null>(null)
  const marker = useRef<Marker | null>(null)
  const fitted = useRef(false)
  const latest = useRef({ shipments, selectedId, onSelect, onMove })

  useEffect(() => {
    latest.current = { shipments, selectedId, onSelect, onMove }
  })

  useEffect(() => {
    if (!container.current) return
    const instance = new MapLibreMap({ container: container.current, style: MAP_STYLE, center: MENDOZA, zoom: 11 })
    instance.addControl(new NavigationControl({ showCompass: false }), 'top-right')

    instance.on('load', () => {
      const { shipments: s, selectedId: sel } = latest.current
      instance.addSource('shipments', { type: 'geojson', data: shipmentPoints(s, sel) })
      instance.addLayer({
        id: 'shipments',
        type: 'circle',
        source: 'shipments',
        filter: ['!', ['get', 'selected']],
        paint: {
          'circle-radius': 7,
          'circle-color': ['get', 'color'],
          'circle-stroke-color': '#ffffff',
          'circle-stroke-width': 2,
        },
      })
    })
    instance.on('click', 'shipments', (event: MapLayerMouseEvent) => {
      const id = event.features?.[0]?.properties?.id as string | undefined
      if (id) latest.current.onSelect(id)
    })
    instance.on('mouseenter', 'shipments', () => (instance.getCanvas().style.cursor = 'pointer'))
    instance.on('mouseleave', 'shipments', () => (instance.getCanvas().style.cursor = ''))

    map.current = instance
    exposeMapForTests('shipments', instance)
    return () => {
      marker.current?.remove()
      instance.remove()
      map.current = null
      exposeMapForTests('shipments', null)
    }
  }, [])

  // Puntos de todos los envíos y encuadre inicial.
  useEffect(() => {
    const instance = map.current
    if (!instance) return
    const update = () => {
      instance.getSource<GeoJSONSource>('shipments')?.setData(shipmentPoints(shipments, selectedId))
      if (!fitted.current && shipments.length > 0) {
        const bounds = new LngLatBounds()
        shipments.forEach((s) => bounds.extend([s.location.lon, s.location.lat]))
        instance.fitBounds(bounds, { padding: 48, maxZoom: 15, duration: 0 })
        fitted.current = true
      }
    }
    if (instance.isStyleLoaded()) update()
    else instance.once('load', update)
  }, [shipments, selectedId])

  // Marcador arrastrable del envío elegido.
  useEffect(() => {
    const instance = map.current
    marker.current?.remove()
    marker.current = null
    const selected = shipments.find((s) => s.id === selectedId)
    if (!instance || !selected) return

    const lngLat: [number, number] = [selected.location.lon, selected.location.lat]
    const m = new Marker({ draggable: true, color: '#b45309' }).setLngLat(lngLat).addTo(instance)
    m.on('dragend', () => {
      const { lat, lng } = m.getLngLat()
      latest.current.onMove(selected.id, { lat: Number(lat.toFixed(6)), lon: Number(lng.toFixed(6)) })
    })
    marker.current = m
    instance.easeTo({ center: lngLat, zoom: Math.max(instance.getZoom(), 15) })
  }, [selectedId, shipments])

  return <div ref={container} className="h-full min-h-80 w-full" aria-label="Mapa de envíos" />
}
