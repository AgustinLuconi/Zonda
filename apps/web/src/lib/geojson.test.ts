import { describe, expect, it } from 'vitest'
import type { DriverRoute, Plan, PlanDetail, Shipment } from './api'
import { demoRequest, demoShipments } from './demo'
import { UNASSIGNED_COLOR, routeColor } from './format'
import {
  APPROXIMATE_COLOR,
  CONFIRMED_COLOR,
  driverRouteLine,
  driverStopPoints,
  routeLines,
  savedRouteLines,
  savedStopPoints,
  shipmentPoints,
  stopPoints,
} from './geojson'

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

describe('planes guardados', () => {
  const plan: PlanDetail = {
    id: 'p1',
    name: 'Reparto',
    service_date: '2026-12-23',
    status: 'draft',
    engine: 'greedy',
    total_distance_m: 1000,
    total_duration_s: 600,
    route_count: 1,
    stop_count: 2,
    unassigned_count: 0,
    created_at: '2026-12-22T00:00:00Z',
    confirmed_at: null,
    depots: [{ id: 'd1', name: 'Centro', address: null, location: { lat: -32.89, lon: -68.84 } }],
    unassigned: [],
    routes: [
      {
        id: 'r1',
        vehicle_id: 'v1',
        vehicle_name: 'Camioneta',
        depot_id: 'd1',
        distance_m: 1000,
        duration_s: 600,
        start: '08:00',
        end: '09:00',
        load_kg: 5,
        warnings: [],
        geometry: null,
        stops: [
          {
            id: 'st1',
            sequence: 1,
            shipment_id: 's1',
            reference: 'A',
            recipient_name: 'Ana',
            address: 'Calle 1',
            location: { lat: -32.9, lon: -68.85 },
            arrival: '08:10',
            load_after_kg: 3,
            status: 'pending',
            note: null,
            received_by: null,
            has_photo: false,
            has_signature: false,
          },
          {
            id: 'st2',
            sequence: 2,
            shipment_id: 's2',
            reference: 'B',
            recipient_name: 'Beto',
            address: 'Calle 2',
            location: { lat: -32.91, lon: -68.86 },
            arrival: '08:20',
            load_after_kg: 0,
            status: 'pending',
            note: null,
            received_by: null,
            has_photo: false,
            has_signature: false,
          },
        ],
      },
    ],
  }

  it('cada ruta sale y vuelve a su depósito', () => {
    const [line] = savedRouteLines(plan).features
    expect(line.geometry.coordinates).toEqual([
      [-68.84, -32.89],
      [-68.85, -32.9],
      [-68.86, -32.91],
      [-68.84, -32.89],
    ])
  })

  it('usa el recorrido por calles cuando la API lo manda', () => {
    const streets: [number, number][] = [
      [-68.84, -32.89],
      [-68.845, -32.895],
      [-68.85, -32.9],
    ]
    const withStreets = { ...plan, routes: [{ ...plan.routes[0], geometry: streets }] }
    expect(savedRouteLines(withStreets).features[0].geometry.coordinates).toEqual(streets)
  })

  it('las paradas llevan su número de orden', () => {
    expect(savedStopPoints(plan).features.map((f) => f.properties.label)).toEqual(['1', '2'])
  })
})

describe('vista del chofer', () => {
  const route: DriverRoute = {
    plan_name: 'Reparto',
    vehicle_name: 'Moto',
    depot: { lat: -32.89, lon: -68.84 },
    depot_name: 'Centro',
    start: '08:00',
    end: '10:00',
    distance_m: 5000,
    geometry: null,
    stops: (['delivered', 'pending'] as const).map((status, i) => ({
      id: `s${i}`,
      sequence: i + 1,
      reference: `R${i}`,
      recipient_name: 'Ana',
      address: 'Calle',
      location: { lat: -32.9 - i / 100, lon: -68.85 },
      arrival: '08:10',
      time_window: null,
      weight_kg: 1,
      status,
      note: null,
      received_by: null,
      has_photo: false,
      has_signature: false,
    })),
  }

  it('dibuja la ruta desde y hasta el depósito', () => {
    expect(driverRouteLine(route).features[0].geometry.coordinates).toHaveLength(4)
    const streets: [number, number][] = [
      [-68.84, -32.89],
      [-68.86, -32.92],
    ]
    expect(driverRouteLine({ ...route, geometry: streets }).features[0].geometry.coordinates).toEqual(streets)
    expect(driverRouteLine(null).features).toEqual([])
  })

  it('pinta las paradas hechas de otro color que las pendientes', () => {
    const [done, pending] = driverStopPoints(route).features
    expect(done.properties.color).not.toBe(pending.properties.color)
    expect(pending.properties.label).toBe('2')
  })
})
