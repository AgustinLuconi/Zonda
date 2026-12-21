export interface LatLon {
  lat: number
  lon: number
}

export interface TimeWindow {
  start: string
  end: string
}

export interface PreviewDepot {
  id: string
  name: string
  location: LatLon
}

export interface PreviewVehicle {
  id: string
  name: string
  depot_id: string
  capacity_kg: number
  shift?: TimeWindow
  skills?: string[]
}

export interface PreviewShipment {
  id: string
  location: LatLon
  weight_kg: number
  service_seconds?: number
  time_window?: TimeWindow | null
  required_skills?: string[]
  priority?: number
}

export interface PlanPreviewRequest {
  depots: PreviewDepot[]
  vehicles: PreviewVehicle[]
  shipments: PreviewShipment[]
}

export interface PlannedStop {
  shipment_id: string
  location: LatLon
  arrival: string
  load_after_kg: number
}

export interface PlannedRoute {
  vehicle_id: string
  distance_m: number
  duration_s: number
  start: string
  end: string
  load_kg: number
  stops: PlannedStop[]
}

export interface Plan {
  engine: string
  total_distance_m: number
  total_duration_s: number
  routes: PlannedRoute[]
  unassigned: string[]
}

const API_URL = import.meta.env.VITE_API_URL ?? ''

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function request<T>(path: string, body: unknown): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!response.ok) {
    let detail = response.statusText
    try {
      const data = (await response.json()) as { detail?: unknown }
      detail = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail)
    } catch {
      // La respuesta no era JSON: nos quedamos con el texto del estado.
    }
    throw new ApiError(response.status, detail)
  }
  return (await response.json()) as T
}

export function previewPlan(body: PlanPreviewRequest): Promise<Plan> {
  return request<Plan>('/api/plans/preview', body)
}
