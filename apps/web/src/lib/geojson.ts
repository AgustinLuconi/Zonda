import type { Feature, FeatureCollection, LineString, Point } from 'geojson'
import type { LatLon, Plan, PreviewDepot, PreviewShipment } from './api'
import { UNASSIGNED_COLOR, routeColor } from './format'

const coord = (p: LatLon): [number, number] => [p.lon, p.lat]

export interface RouteProps {
  vehicle_id: string
  color: string
}

/**
 * Una línea por ruta: depósito, paradas en orden y vuelta al depósito.
 * Por ahora es en línea recta; con OSRM se puede pedir la geometría real por calles.
 */
export function routeLines(plan: Plan, depot: PreviewDepot): FeatureCollection<LineString, RouteProps> {
  return {
    type: 'FeatureCollection',
    features: plan.routes.map((route, i) => ({
      type: 'Feature',
      properties: { vehicle_id: route.vehicle_id, color: routeColor(i) },
      geometry: {
        type: 'LineString',
        coordinates: [coord(depot.location), ...route.stops.map((s) => coord(s.location)), coord(depot.location)],
      },
    })),
  }
}

export interface StopProps {
  shipment_id: string
  color: string
  label: string
  assigned: boolean
}

/** Un punto por envío. Si hay plan, lleva el color de su ruta y su número de orden. */
export function stopPoints(shipments: PreviewShipment[], plan: Plan | null): FeatureCollection<Point, StopProps> {
  const assignment = new Map<string, { color: string; order: number }>()
  plan?.routes.forEach((route, i) => {
    route.stops.forEach((stop, order) => {
      assignment.set(stop.shipment_id, { color: routeColor(i), order: order + 1 })
    })
  })
  const features: Feature<Point, StopProps>[] = shipments.map((s) => {
    const found = assignment.get(s.id)
    return {
      type: 'Feature',
      properties: {
        shipment_id: s.id,
        color: found?.color ?? UNASSIGNED_COLOR,
        label: found ? String(found.order) : '',
        assigned: Boolean(found),
      },
      geometry: { type: 'Point', coordinates: coord(s.location) },
    }
  })
  return { type: 'FeatureCollection', features }
}
