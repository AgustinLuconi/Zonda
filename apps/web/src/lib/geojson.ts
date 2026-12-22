import type { Feature, FeatureCollection, LineString, Point } from 'geojson'
import type { DriverRoute, LatLon, Plan, PlanDetail, PreviewDepot, PreviewShipment, Shipment } from './api'
import { UNASSIGNED_COLOR, routeColor } from './format'

const coord = (p: LatLon): [number, number] => [p.lon, p.lat]

export interface RouteProps {
  vehicle_id: string
  color: string
}

/**
 * Una línea por ruta: depósito, paradas en orden y vuelta al depósito.
 * En línea recta: es la demo, que no pasa por la API.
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

export const APPROXIMATE_COLOR = '#d97706'
export const CONFIRMED_COLOR = '#0f766e'

export interface ShipmentPointProps {
  id: string
  reference: string
  color: string
  selected: boolean
}

/** Envíos cargados: en ámbar los ubicados por la dirección (aproximados), en verde el resto. */
export function shipmentPoints(
  shipments: Shipment[],
  selectedId: string | null,
): FeatureCollection<Point, ShipmentPointProps> {
  return {
    type: 'FeatureCollection',
    features: shipments.map((s) => ({
      type: 'Feature',
      properties: {
        id: s.id,
        reference: s.reference,
        color: s.location_source === 'geocoded' ? APPROXIMATE_COLOR : CONFIRMED_COLOR,
        selected: s.id === selectedId,
      },
      geometry: { type: 'Point', coordinates: coord(s.location) },
    })),
  }
}

/** Líneas de un plan guardado: cada ruta sale y vuelve a su propio depósito. */
export function savedRouteLines(plan: PlanDetail): FeatureCollection<LineString, RouteProps> {
  const depots = new Map(plan.depots.map((d) => [d.id, d]))
  return {
    type: 'FeatureCollection',
    features: plan.routes.flatMap((route, i) => {
      const depot = depots.get(route.depot_id)
      const stops = route.stops.map((s) => coord(s.location))
      const straight = depot ? [coord(depot.location), ...stops, coord(depot.location)] : stops
      // Con OSRM la API manda el recorrido por calles; si no, se unen las paradas en línea recta.
      const coordinates = route.geometry && route.geometry.length > 1 ? route.geometry : straight
      if (coordinates.length < 2) return []
      return [
        {
          type: 'Feature' as const,
          properties: { vehicle_id: route.vehicle_id, color: routeColor(i) },
          geometry: { type: 'LineString' as const, coordinates },
        },
      ]
    }),
  }
}

/** Paradas de un plan guardado, con el color de su ruta y su número de orden. */
export function savedStopPoints(plan: PlanDetail): FeatureCollection<Point, StopProps> {
  return {
    type: 'FeatureCollection',
    features: plan.routes.flatMap((route, i) =>
      route.stops.map((stop) => ({
        type: 'Feature' as const,
        properties: {
          shipment_id: stop.shipment_id,
          color: routeColor(i),
          label: String(stop.sequence),
          assigned: true,
        },
        geometry: { type: 'Point' as const, coordinates: coord(stop.location) },
      })),
    ),
  }
}

const STOP_STATUS_COLORS = { pending: '#0f766e', delivered: '#9ca3af', failed: '#be123c' } as const

/** La ruta del chofer: del depósito por cada parada en orden y de vuelta al depósito. */
export function driverRouteLine(route: DriverRoute | null): FeatureCollection<LineString, RouteProps> {
  if (!route || route.stops.length === 0) return { type: 'FeatureCollection', features: [] }
  return {
    type: 'FeatureCollection',
    features: [
      {
        type: 'Feature',
        properties: { vehicle_id: route.vehicle_name, color: routeColor(1) },
        geometry: {
          type: 'LineString',
          coordinates:
            route.geometry && route.geometry.length > 1
              ? route.geometry
              : [coord(route.depot), ...route.stops.map((s) => coord(s.location)), coord(route.depot)],
        },
      },
    ],
  }
}

/** Paradas del chofer numeradas; en gris las entregadas y en rojo las que no se pudieron entregar. */
export function driverStopPoints(route: DriverRoute | null): FeatureCollection<Point, StopProps> {
  return {
    type: 'FeatureCollection',
    features: (route?.stops ?? []).map((stop) => ({
      type: 'Feature' as const,
      properties: {
        shipment_id: stop.reference,
        color: STOP_STATUS_COLORS[stop.status],
        label: String(stop.sequence),
        assigned: true,
      },
      geometry: { type: 'Point' as const, coordinates: coord(stop.location) },
    })),
  }
}
