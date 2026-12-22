import type { PlanDetail, RouteAssignment } from './api'

/** Las rutas del plan como las pide la API para guardarlas: vehículo y envíos en orden. */
export function assignmentOf(plan: PlanDetail): RouteAssignment[] {
  return plan.routes.map((r) => ({ vehicle_id: r.vehicle_id, shipment_ids: r.stops.map((s) => s.shipment_id) }))
}

function without(routes: RouteAssignment[], shipmentId: string): RouteAssignment[] {
  return routes.map((r) => ({ ...r, shipment_ids: r.shipment_ids.filter((id) => id !== shipmentId) }))
}

function dropEmpty(routes: RouteAssignment[]): RouteAssignment[] {
  return routes.filter((r) => r.shipment_ids.length > 0)
}

/**
 * Pasa un envío a otra ruta (al final) o lo deja sin asignar (vehicleId null).
 * Si el vehículo todavía no tiene ruta, se la crea.
 */
export function moveStop(routes: RouteAssignment[], shipmentId: string, vehicleId: string | null): RouteAssignment[] {
  const rest = without(routes, shipmentId)
  if (vehicleId === null) return dropEmpty(rest)
  const target = rest.find((r) => r.vehicle_id === vehicleId)
  if (target) target.shipment_ids = [...target.shipment_ids, shipmentId]
  else rest.push({ vehicle_id: vehicleId, shipment_ids: [shipmentId] })
  return dropEmpty(rest)
}

/** Adelanta (-1) o atrasa (+1) una parada dentro de su ruta. Fuera de rango no cambia nada. */
export function shiftStop(routes: RouteAssignment[], shipmentId: string, delta: -1 | 1): RouteAssignment[] {
  return routes.map((r) => {
    const i = r.shipment_ids.indexOf(shipmentId)
    const j = i + delta
    if (i < 0 || j < 0 || j >= r.shipment_ids.length) return r
    const ids = [...r.shipment_ids]
    ;[ids[i], ids[j]] = [ids[j], ids[i]]
    return { ...r, shipment_ids: ids }
  })
}
