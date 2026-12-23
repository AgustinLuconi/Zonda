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

export type Role = 'admin' | 'dispatcher' | 'driver'

export interface User {
  id: string
  email: string
  full_name: string
  role: Role
  is_active: boolean
}

export interface TokenResponse {
  access_token: string
  token_type: string
  expires_in: number
  user: User
}

const API_URL = import.meta.env.VITE_API_URL ?? ''

let accessToken: string | null = null
let onUnauthorized: (() => void) | null = null

/** Token que se manda en cada pedido. Lo maneja el contexto de autenticación. */
export function setAccessToken(token: string | null): void {
  accessToken = token
}

/** Se llama cuando la API responde 401: la sesión venció o el usuario fue desactivado. */
export function setUnauthorizedHandler(handler: (() => void) | null): void {
  onUnauthorized = handler
}

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function send(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers)
  if (accessToken) headers.set('Authorization', `Bearer ${accessToken}`)
  const response = await fetch(`${API_URL}${path}`, { ...init, headers })
  if (response.status === 401 && accessToken) onUnauthorized?.()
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
  return response
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await send(path, init)
  return (await response.json()) as T
}

function postJson<T>(path: string, body: unknown): Promise<T> {
  return request<T>(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

export function login(email: string, password: string): Promise<TokenResponse> {
  // La API sigue el estándar OAuth2: formulario con "username" y "password".
  return request<TokenResponse>('/api/auth/login', {
    method: 'POST',
    body: new URLSearchParams({ username: email, password }),
  })
}

export function fetchMe(): Promise<User> {
  return request<User>('/api/auth/me')
}

export function previewPlan(body: PlanPreviewRequest): Promise<Plan> {
  return postJson<Plan>('/api/plans/preview', body)
}

export type ShipmentStatus = 'pending' | 'planned' | 'delivered' | 'failed' | 'cancelled'

export interface Shipment {
  id: string
  reference: string
  recipient_name: string
  address: string
  location: LatLon
  /** file: vino con coordenadas; geocoded: ubicada por la dirección (aproximada); manual: corregida a mano. */
  location_source: 'file' | 'geocoded' | 'manual'
  weight_kg: number
  service_seconds: number
  time_window: TimeWindow | null
  required_skills: string[]
  priority: number
  status: ShipmentStatus
}

export interface ImportRowError {
  row: number
  field: string | null
  message: string
}

export interface ImportResult {
  dry_run: boolean
  total_rows: number
  valid_rows: number
  created: number
  geocoded: number
  errors: ImportRowError[]
}

export function listShipments(): Promise<Shipment[]> {
  return request<Shipment[]>('/api/shipments?limit=500')
}

/** Con dryRun solo valida el archivo; sin dryRun guarda los envíos si no hay errores. */
export function importShipments(file: File, dryRun: boolean): Promise<ImportResult> {
  const form = new FormData()
  form.append('file', file)
  return request<ImportResult>(`/api/shipments/import?dry_run=${dryRun}`, { method: 'POST', body: form })
}

export async function downloadTemplate(): Promise<Blob> {
  const response = await send('/api/shipments/import/template')
  return response.blob()
}

export function updateShipmentLocation(id: string, location: LatLon): Promise<Shipment> {
  return request<Shipment>(`/api/shipments/${encodeURIComponent(id)}/location`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ location }),
  })
}

// ---------- Flota ----------

export interface Depot {
  id: string
  name: string
  address: string | null
  location: LatLon
}

export interface Vehicle {
  id: string
  name: string
  plate: string | null
  depot_id: string
  capacity_kg: number
  shift: TimeWindow
  skills: string[]
  driver_id: string | null
}

export type DepotInput = Omit<Depot, 'id'>
export type VehicleInput = Omit<Vehicle, 'id' | 'skills' | 'driver_id'> & { skills?: string[] }

export function listDepots(): Promise<Depot[]> {
  return request<Depot[]>('/api/depots')
}

export function createDepot(body: DepotInput): Promise<Depot> {
  return postJson<Depot>('/api/depots', body)
}

export function listVehicles(): Promise<Vehicle[]> {
  return request<Vehicle[]>('/api/vehicles')
}

export function createVehicle(body: VehicleInput): Promise<Vehicle> {
  return postJson<Vehicle>('/api/vehicles', body)
}

/** Asigna el chofer de un vehículo (null para sacarlo). */
export function setVehicleDriver(vehicleId: string, driverId: string | null): Promise<Vehicle> {
  return request<Vehicle>(`/api/vehicles/${encodeURIComponent(vehicleId)}/driver`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ driver_id: driverId }),
  })
}

// ---------- Usuarios (solo administradores) ----------

export interface UserInput {
  email: string
  full_name: string
  role: Role
  password: string
}

export function listUsers(): Promise<User[]> {
  return request<User[]>('/api/users')
}

export function createUser(body: UserInput): Promise<User> {
  return postJson<User>('/api/users', body)
}

export function updateUser(
  id: string,
  body: Partial<Pick<User, 'full_name' | 'role' | 'is_active'>> & { password?: string },
): Promise<User> {
  return request<User>(`/api/users/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

// ---------- Vista del chofer ----------

export type StopStatus = 'pending' | 'delivered' | 'failed'

export interface DriverStop {
  id: string
  sequence: number
  reference: string
  recipient_name: string
  address: string
  location: LatLon
  arrival: string
  time_window: TimeWindow | null
  weight_kg: number
  status: StopStatus
  note: string | null
  received_by: string | null
  has_photo: boolean
  has_signature: boolean
}

export interface DriverRoute {
  plan_name: string
  vehicle_name: string
  depot: LatLon
  depot_name: string
  start: string
  end: string
  distance_m: number
  geometry: [number, number][] | null
  stops: DriverStop[]
}

export interface DriverDay {
  service_date: string
  vehicle_name: string | null
  route: DriverRoute | null
}

export function myRoute(date?: string): Promise<DriverDay> {
  return request<DriverDay>(`/api/driver/route${date ? `?date=${date}` : ''}`)
}

export interface DeliveryProof {
  receivedBy?: string
  photo?: Blob | null
  signature?: Blob | null
}

/** Marca la parada como entregada, con la prueba de entrega que haya (todo opcional). */
export function markDelivered(stopId: string, proof: DeliveryProof = {}): Promise<DriverStop> {
  const form = new FormData()
  if (proof.receivedBy?.trim()) form.append('received_by', proof.receivedBy.trim())
  if (proof.photo) form.append('photo', proof.photo, 'foto.jpg')
  if (proof.signature) form.append('signature', proof.signature, 'firma.png')
  return request<DriverStop>(`/api/driver/stops/${encodeURIComponent(stopId)}/delivered`, {
    method: 'POST',
    body: form,
  })
}

export type ProofKind = 'photo' | 'signature'

export function driverProofPath(stopId: string, kind: ProofKind): string {
  return `/api/driver/stops/${encodeURIComponent(stopId)}/${kind}`
}

export function planProofPath(planId: string, stopId: string, kind: ProofKind): string {
  return `/api/plans/${encodeURIComponent(planId)}/stops/${encodeURIComponent(stopId)}/${kind}`
}

/** Baja una imagen protegida (con el token de la sesión) y la devuelve como blob. */
export async function fetchImage(path: string): Promise<Blob> {
  const response = await send(path)
  return response.blob()
}

export function markFailed(stopId: string, reason: string): Promise<DriverStop> {
  return postJson<DriverStop>(`/api/driver/stops/${encodeURIComponent(stopId)}/failed`, { reason })
}

export function resetStop(stopId: string): Promise<DriverStop> {
  return postJson<DriverStop>(`/api/driver/stops/${encodeURIComponent(stopId)}/reset`, {})
}

export interface GeocodeResult {
  location: LatLon
  normalized_address: string
}

export function geocode(address: string): Promise<GeocodeResult> {
  return postJson<GeocodeResult>('/api/geocode', { address })
}

// ---------- Planes guardados ----------

export type PlanStatus = 'draft' | 'confirmed' | 'cancelled'

export interface SavedStop {
  id: string
  sequence: number
  shipment_id: string
  reference: string
  recipient_name: string
  address: string
  location: LatLon
  arrival: string
  load_after_kg: number
  status: StopStatus
  note: string | null
  received_by: string | null
  has_photo: boolean
  has_signature: boolean
}

export interface SavedRoute {
  id: string
  vehicle_id: string
  vehicle_name: string
  depot_id: string
  distance_m: number
  duration_s: number
  start: string
  end: string
  load_kg: number
  stops: SavedStop[]
  /** Problemas de la ruta: se pasa de capacidad, llega tarde a una parada o vuelve tarde. */
  warnings: string[]
  /** Recorrido por calles como [lon, lat]; null si la API no usa OSRM. */
  geometry: [number, number][] | null
}

export interface PlanSummary {
  id: string
  name: string
  service_date: string
  status: PlanStatus
  engine: string
  total_distance_m: number
  total_duration_s: number
  route_count: number
  stop_count: number
  unassigned_count: number
  created_at: string
  confirmed_at: string | null
}

export interface PlanDetail extends PlanSummary {
  depots: Depot[]
  routes: SavedRoute[]
  unassigned: { shipment_id: string; reference: string }[]
}

export function listPlans(): Promise<PlanSummary[]> {
  return request<PlanSummary[]>('/api/plans')
}

export function getPlan(id: string): Promise<PlanDetail> {
  return request<PlanDetail>(`/api/plans/${encodeURIComponent(id)}`)
}

/** Arma un plan con los vehículos y los envíos pendientes, y lo guarda como borrador. */
export function createPlan(body: { service_date?: string; name?: string }): Promise<PlanDetail> {
  return postJson<PlanDetail>('/api/plans', body)
}

export function confirmPlan(id: string): Promise<PlanDetail> {
  return postJson<PlanDetail>(`/api/plans/${encodeURIComponent(id)}/confirm`, {})
}

export function cancelPlan(id: string): Promise<PlanDetail> {
  return postJson<PlanDetail>(`/api/plans/${encodeURIComponent(id)}/cancel`, {})
}

export async function deletePlan(id: string): Promise<void> {
  await send(`/api/plans/${encodeURIComponent(id)}`, { method: 'DELETE' })
}

export interface RouteAssignment {
  vehicle_id: string
  shipment_ids: string[]
}

/** Ajuste manual de un borrador: guarda las rutas en este orden y recalcula horarios. */
export function updatePlanRoutes(id: string, routes: RouteAssignment[]): Promise<PlanDetail> {
  return request<PlanDetail>(`/api/plans/${encodeURIComponent(id)}/routes`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ routes }),
  })
}

export function reoptimizePlan(id: string): Promise<PlanDetail> {
  return postJson<PlanDetail>(`/api/plans/${encodeURIComponent(id)}/reoptimize`, {})
}

// ---------- Cálculo en segundo plano ----------

export type JobStatus = 'queued' | 'running' | 'done' | 'failed'

export interface PlanJob {
  id: string
  kind: 'create' | 'reoptimize'
  status: JobStatus
  plan_id: string | null
  error: string | null
  created_at: string
  started_at: string | null
  finished_at: string | null
}

/** Deja en la cola el cálculo de un plan nuevo con los vehículos y los envíos pendientes. */
export function createPlanJob(body: { service_date?: string; name?: string }): Promise<PlanJob> {
  return postJson<PlanJob>('/api/plan-jobs', { kind: 'create', ...body })
}

/** Deja en la cola volver a optimizar un borrador. */
export function reoptimizePlanJob(planId: string): Promise<PlanJob> {
  return postJson<PlanJob>('/api/plan-jobs', { kind: 'reoptimize', plan_id: planId })
}

export function getPlanJob(id: string): Promise<PlanJob> {
  return request<PlanJob>(`/api/plan-jobs/${encodeURIComponent(id)}`)
}

export function isJobFinished(job: PlanJob): boolean {
  return job.status === 'done' || job.status === 'failed'
}

// ---------- Ubicación en vivo ----------

export interface VehiclePosition {
  vehicle_id: string
  vehicle_name: string
  driver_name: string | null
  location: { lat: number; lon: number }
  accuracy_m: number | null
  heading: number | null
  speed_mps: number | null
  recorded_at: string
}

/** Última posición de cada vehículo que mandó la app del chofer. */
export function listPositions(): Promise<VehiclePosition[]> {
  return request<VehiclePosition[]>('/api/tracking/positions')
}
