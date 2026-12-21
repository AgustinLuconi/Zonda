import type { PlanPreviewRequest, PreviewShipment } from './api'

/** Generador pseudoaleatorio con semilla, para que la demo sea siempre igual. */
export function seededRandom(seed: number): () => number {
  let state = seed >>> 0
  return () => {
    state = (state * 1664525 + 1013904223) >>> 0
    return state / 2 ** 32
  }
}

const DEPOT = { id: 'dep-1', name: 'Depósito Godoy Cruz', location: { lat: -32.928, lon: -68.858 } }

// Rectángulo aproximado del Gran Mendoza.
const BOUNDS = { south: -32.975, north: -32.845, west: -68.905, east: -68.765 }

export function demoShipments(count = 24, seed = 7): PreviewShipment[] {
  const random = seededRandom(seed)
  return Array.from({ length: count }, (_, i) => {
    const lat = BOUNDS.south + random() * (BOUNDS.north - BOUNDS.south)
    const lon = BOUNDS.west + random() * (BOUNDS.east - BOUNDS.west)
    const morning = random() < 0.25
    return {
      id: `ENV-${String(i + 1).padStart(3, '0')}`,
      location: { lat: Number(lat.toFixed(5)), lon: Number(lon.toFixed(5)) },
      weight_kg: Math.round(5 + random() * 35),
      service_seconds: 300,
      time_window: morning ? { start: '09:00', end: '12:00' } : null,
    }
  })
}

export function demoRequest(): PlanPreviewRequest {
  return {
    depots: [DEPOT],
    vehicles: [
      { id: 'camioneta-1', name: 'Camioneta 1', depot_id: DEPOT.id, capacity_kg: 250 },
      { id: 'camioneta-2', name: 'Camioneta 2', depot_id: DEPOT.id, capacity_kg: 250 },
      {
        id: 'utilitario-1',
        name: 'Utilitario',
        depot_id: DEPOT.id,
        capacity_kg: 120,
        shift: { start: '09:00', end: '14:00' },
      },
    ],
    shipments: demoShipments(),
  }
}
