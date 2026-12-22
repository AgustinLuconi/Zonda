import { describe, expect, it } from 'vitest'
import type { Plan, Shipment } from './api'
import { demoRequest, demoShipments } from './demo'
import { UNASSIGNED_COLOR, routeColor } from './format'
import { APPROXIMATE_COLOR, CONFIRMED_COLOR, routeLines, shipmentPoints, stopPoints } from './geojson'

const request = demoRequest()
const depot = request.depots[0]
const [a, b, c] = request.shipments

const plan: Plan = {
  engine: 'greedy',
  total_distance_m: 1000,
  total_duration_s: 600,
  unassigned: [c.id],
  routes: [
    {
      vehicle_id: 'camioneta-1',
      distance_m: 1000,
      duration_s: 600,
      start: '08:00',
      end: '08:10',
      load_kg: 10,
      stops: [
        { shipment_id: a.id, location: a.location, arrival: '08:03', load_after_kg: 5 },
        { shipment_id: b.id, location: b.location, arrival: '08:06', load_after_kg: 0 },
      ],
    },
  ],
}

describe('routeLines', () => {
  it('arma la línea desde y hasta el depósito', () => {
    const line = routeLines(plan, depot).features[0]
    expect(line.geometry.coordinates).toHaveLength(4)
    expect(line.geometry.coordinates[0]).toEqual([depot.location.lon, depot.location.lat])
    expect(line.geometry.coordinates.at(-1)).toEqual([depot.location.lon, depot.location.lat])
    expect(line.properties.color).toBe(routeColor(0))
  })
})

describe('stopPoints', () => {
  it('numera las paradas y marca las que quedaron sin asignar', () => {
    const points = stopPoints([a, b, c], plan).features
    expect(points.map((p) => p.properties.label)).toEqual(['1', '2', ''])
    expect(points[2].properties.color).toBe(UNASSIGNED_COLOR)
    expect(points[2].properties.assigned).toBe(false)
  })

  it('sin plan, todos los puntos van en gris', () => {
    const points = stopPoints([a], null).features
    expect(points[0].properties.color).toBe(UNASSIGNED_COLOR)
  })
})

describe('demo', () => {
  it('siempre genera los mismos envíos', () => {
    expect(demoShipments(3)).toEqual(demoShipments(3))
    expect(request.shipments).toHaveLength(24)
  })
})

describe('shipmentPoints', () => {
  const shipment = (id: string, source: Shipment['location_source']): Shipment => ({
    id,
    reference: id,
    recipient_name: 'x',
    address: 'x',
    location: { lat: -32.9, lon: -68.8 },
    location_source: source,
    weight_kg: 1,
    service_seconds: 300,
    time_window: null,
    required_skills: [],
    priority: 0,
    status: 'pending',
  })

  it('pinta en ámbar las ubicaciones aproximadas y marca la elegida', () => {
    const points = shipmentPoints([shipment('a', 'geocoded'), shipment('b', 'manual')], 'b').features
    expect(points[0].properties.color).toBe(APPROXIMATE_COLOR)
    expect(points[1].properties.color).toBe(CONFIRMED_COLOR)
    expect(points[1].properties.selected).toBe(true)
    expect(points[0].geometry.coordinates).toEqual([-68.8, -32.9])
  })
})
