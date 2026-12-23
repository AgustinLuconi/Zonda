import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import {
  cancelPlan,
  confirmPlan,
  createPlanJob,
  listPositions,
  deletePlan,
  getPlan,
  listPlans,
  listVehicles,
  planProofPath,
  reoptimizePlanJob,
  updatePlanRoutes,
  type PlanDetail,
  type PlanStatus,
  type RouteAssignment,
} from '../lib/api'
import { formatDuration, formatKg, formatKm, routeColor } from '../lib/format'
import { savedRouteLines, savedStopPoints } from '../lib/geojson'
import { assignmentOf, moveStop, shiftStop } from '../lib/planEdit'
import { usePlanJob } from '../lib/usePlanJob'
import { ProofImage } from './ProofImage'
import { RouteMap } from './RouteMap'

const STATUS: Record<PlanStatus, { label: string; className: string }> = {
  draft: { label: 'Borrador', className: 'bg-amber-100 text-amber-800' },
  confirmed: { label: 'Confirmado', className: 'bg-emerald-100 text-emerald-800' },
  cancelled: { label: 'Anulado', className: 'bg-stone-200 text-stone-600' },
}

const EMPTY = { type: 'FeatureCollection' as const, features: [] }

function today(): string {
  const now = new Date()
  const local = new Date(now.getTime() - now.getTimezoneOffset() * 60_000)
  return local.toISOString().slice(0, 10)
}

function formatDate(iso: string): string {
  const [y, m, d] = iso.split('-')
  return `${d}/${m}/${y}`
}

function StatusBadge({ status }: { status: PlanStatus }) {
  const { label, className } = STATUS[status]
  return <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${className}`}>{label}</span>
}

export function PlansPage() {
  const queryClient = useQueryClient()
  const [serviceDate, setServiceDate] = useState(today)
  const [selectedId, setSelectedId] = useState<string | null>(null)

  const plans = useQuery({ queryKey: ['plans'], queryFn: listPlans })
  const selected = useQuery({
    queryKey: ['plans', selectedId],
    queryFn: () => getPlan(selectedId as string),
    enabled: selectedId !== null,
  })

  function show(plan: PlanDetail | null) {
    if (plan) queryClient.setQueryData(['plans', plan.id], plan)
    setSelectedId(plan?.id ?? null)
    void queryClient.invalidateQueries({ queryKey: ['plans'], exact: true })
    void queryClient.invalidateQueries({ queryKey: ['shipments'] })
  }

  // Armar y re-optimizar se calculan en segundo plano: el pedido vuelve enseguida y el plan
  // aparece cuando el proceso termina.
  const [notice, setNotice] = useState<string | null>(null)
  const openFinished = (message: string) => async (planId: string) => {
    show(await getPlan(planId))
    setNotice(message)
  }
  const createJob = usePlanJob(openFinished('El plan está listo.'))
  const reoptimizeJob = usePlanJob(openFinished('El plan se volvió a optimizar.'))
  const create = useMutation({
    mutationFn: () => createPlanJob({ service_date: serviceDate }),
    onMutate: () => setNotice(null),
    onSuccess: createJob.start,
  })
  const confirm = useMutation({ mutationFn: confirmPlan, onSuccess: show })
  const cancel = useMutation({ mutationFn: cancelPlan, onSuccess: show })
  const remove = useMutation({ mutationFn: deletePlan, onSuccess: () => show(null) })
  const edit = useMutation({
    mutationFn: ({ id, routes }: { id: string; routes: RouteAssignment[] }) => updatePlanRoutes(id, routes),
    onSuccess: show,
  })
  const reoptimize = useMutation({
    mutationFn: reoptimizePlanJob,
    onMutate: () => setNotice(null),
    onSuccess: reoptimizeJob.start,
  })
  const vehicles = useQuery({ queryKey: ['vehicles'], queryFn: listVehicles })

  const plan = selected.data ?? null
  // Con un plan confirmado, el mapa muestra dónde está cada vehículo según la app del chofer.
  const live = plan?.status === 'confirmed'
  const positions = useQuery({
    queryKey: ['positions'],
    queryFn: listPositions,
    enabled: live,
    refetchInterval: 15_000,
  })
  const planVehicles = new Set(plan?.routes.map((r) => r.vehicle_id) ?? [])
  const livePositions = live ? (positions.data ?? []).filter((p) => planVehicles.has(p.vehicle_id)) : []
  const routes = useMemo(() => (plan ? savedRouteLines(plan) : EMPTY), [plan])
  const stops = useMemo(() => (plan ? savedStopPoints(plan) : EMPTY), [plan])
  const references = useMemo(() => {
    const names = new Map<string, string>()
    plan?.routes.forEach((r) => r.stops.forEach((s) => names.set(s.shipment_id, `${s.reference} · ${s.recipient_name}`)))
    return names
  }, [plan])

  const busy =
    confirm.isPending ||
    cancel.isPending ||
    remove.isPending ||
    edit.isPending ||
    reoptimize.isPending ||
    reoptimizeJob.running
  const actionError =
    confirm.error?.message ??
    cancel.error?.message ??
    remove.error?.message ??
    edit.error?.message ??
    reoptimize.error?.message ??
    reoptimizeJob.error
  const editable = plan?.status === 'draft'

  function change(next: RouteAssignment[]) {
    if (plan) edit.mutate({ id: plan.id, routes: next })
  }

  // Se llama como función (no como componente) para que el selector no se vuelva a montar en cada render.
  function moveSelect(shipmentId: string, current: string | null, label: string) {
    return (
      <select
        aria-label={label}
        disabled={busy}
        value={current ?? ''}
        onChange={(e) => plan && change(moveStop(assignmentOf(plan), shipmentId, e.target.value || null))}
        className="max-w-28 rounded border border-stone-300 bg-white px-1 py-0.5 text-xs text-stone-700"
      >
        <option value="">Sin asignar</option>
        {(vehicles.data ?? []).map((v) => (
          <option key={v.id} value={v.id}>
            {v.name}
          </option>
        ))}
      </select>
    )
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col md:flex-row">
      <aside className="flex w-full flex-col gap-5 overflow-y-auto border-r border-stone-200 bg-white p-5 md:w-96">
        <header>
          <h1 className="text-xl font-semibold text-stone-900">Planes de reparto</h1>
          <p className="mt-1 text-sm text-stone-500">
            Se arman con los vehículos cargados y los envíos pendientes, y quedan guardados.
          </p>
        </header>

        <form
          className="flex items-end gap-2"
          onSubmit={(event) => {
            event.preventDefault()
            create.mutate()
          }}
        >
          <label className="flex flex-col text-xs text-stone-500">
            Día
            <input
              type="date"
              required
              value={serviceDate}
              onChange={(e) => setServiceDate(e.target.value)}
              className="mt-1 rounded-lg border border-stone-300 px-2 py-2 text-sm text-stone-900"
            />
          </label>
          <button
            type="submit"
            disabled={create.isPending || createJob.running}
            className="flex-1 rounded-lg bg-zonda-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-zonda-700 disabled:cursor-wait disabled:opacity-70"
          >
            {create.isPending || createJob.running ? 'Calculando…' : 'Armar plan'}
          </button>
        </form>
        {(create.error || createJob.error) && (
          <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
            {create.error?.message ?? createJob.error}
          </p>
        )}
        {(createJob.running || reoptimizeJob.running) && (
          <p role="status" className="rounded-lg bg-zonda-50 p-3 text-sm text-stone-700">
            Calculando el plan en segundo plano. Podés seguir usando el panel; aparece acá cuando termine.
          </p>
        )}
        {notice && !createJob.running && !reoptimizeJob.running && (
          <p role="status" className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-800">
            {notice}
          </p>
        )}

        <section aria-label="Planes guardados" className="flex flex-col gap-2">
          {plans.isLoading && <p className="text-sm text-stone-500">Cargando planes…</p>}
          {plans.data?.length === 0 && <p className="text-sm text-stone-500">Todavía no hay planes guardados.</p>}
          {plans.data?.map((p) => (
            <button
              key={p.id}
              type="button"
              onClick={() => setSelectedId(p.id)}
              aria-current={p.id === selectedId ? 'true' : undefined}
              className={`rounded-lg border p-3 text-left ${
                p.id === selectedId ? 'border-zonda-600 bg-zonda-50' : 'border-stone-200 hover:border-stone-300'
              }`}
            >
              <div className="flex items-center gap-2">
                <span className="font-medium text-stone-900">{p.name}</span>
                <span className="ml-auto">
                  <StatusBadge status={p.status} />
                </span>
              </div>
              <p className="mt-1 text-xs text-stone-500">
                {formatDate(p.service_date)} · {p.route_count} rutas · {p.stop_count} paradas
                {p.unassigned_count > 0 && ` · ${p.unassigned_count} sin asignar`}
              </p>
            </button>
          ))}
        </section>

        {plan && (
          <section aria-label="Detalle del plan" className="flex flex-col gap-4 border-t border-stone-200 pt-4">
            <div className="flex items-center gap-2">
              <h2 className="font-semibold text-stone-900">{plan.name}</h2>
              <StatusBadge status={plan.status} />
            </div>
            <dl className="grid grid-cols-2 gap-3">
              <div className="rounded-lg bg-zonda-50 p-3">
                <dt className="text-xs text-stone-500">Distancia total</dt>
                <dd className="text-lg font-semibold text-stone-900">{formatKm(plan.total_distance_m)}</dd>
              </div>
              <div className="rounded-lg bg-zonda-50 p-3">
                <dt className="text-xs text-stone-500">Tiempo total</dt>
                <dd className="text-lg font-semibold text-stone-900">{formatDuration(plan.total_duration_s)}</dd>
              </div>
            </dl>

            <div className="flex gap-2">
              {plan.status === 'draft' && (
                <>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => reoptimize.mutate(plan.id)}
                    title="Vuelve a repartir los envíos de este plan entre todos los vehículos"
                    className="rounded-lg border border-stone-300 px-3 py-2 text-sm text-stone-700 hover:bg-stone-50 disabled:opacity-70"
                  >
                    Optimizar de nuevo
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => confirm.mutate(plan.id)}
                    className="flex-1 rounded-lg bg-zonda-600 px-3 py-2 text-sm font-semibold text-white hover:bg-zonda-700 disabled:opacity-70"
                  >
                    Confirmar plan
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => remove.mutate(plan.id)}
                    className="rounded-lg border border-stone-300 px-3 py-2 text-sm text-stone-700 hover:bg-stone-50 disabled:opacity-70"
                  >
                    Descartar
                  </button>
                </>
              )}
              {plan.status === 'confirmed' && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => {
                    if (window.confirm('¿Anular el plan? Sus envíos vuelven a quedar pendientes.')) cancel.mutate(plan.id)
                  }}
                  className="rounded-lg border border-red-300 px-3 py-2 text-sm text-red-700 hover:bg-red-50 disabled:opacity-70"
                >
                  Anular plan
                </button>
              )}
              {plan.status === 'cancelled' && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => remove.mutate(plan.id)}
                  className="rounded-lg border border-stone-300 px-3 py-2 text-sm text-stone-700 hover:bg-stone-50 disabled:opacity-70"
                >
                  Borrar
                </button>
              )}
            </div>
            {actionError && (
              <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
                {actionError}
              </p>
            )}

            <ol className="flex flex-col gap-3">
              {plan.routes.map((route, i) => (
                <li key={route.id} className="rounded-lg border border-stone-200 p-3">
                  <div className="flex items-center gap-2">
                    <span className="h-3 w-3 rounded-full" style={{ backgroundColor: routeColor(i) }} />
                    <h3 className="font-medium text-stone-900">{route.vehicle_name}</h3>
                    <span className="ml-auto text-xs text-stone-500">
                      {route.start} a {route.end}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-stone-500">
                    {route.stops.length} paradas · {formatKm(route.distance_m)} · {formatKg(route.load_kg)}
                  </p>
                  {route.warnings.length > 0 && (
                    <ul className="mt-2 flex flex-col gap-1 rounded bg-amber-50 p-2 text-xs text-amber-800">
                      {route.warnings.map((w) => (
                        <li key={w}>{w}</li>
                      ))}
                    </ul>
                  )}
                  <ol className="mt-2 flex flex-col gap-1 text-sm">
                    {route.stops.map((stop, index) => (
                      <li key={stop.shipment_id} className="flex gap-2">
                        <span className="w-5 text-right text-stone-400">{stop.sequence}</span>
                        <span className="flex-1 text-stone-800">
                          {stop.reference} · {stop.recipient_name}
                          <span className="block text-xs text-stone-500">{stop.address}</span>
                          {stop.status === 'delivered' && (
                            <span className="block text-xs text-emerald-800">
                              Entregado{stop.received_by && ` · recibió ${stop.received_by}`}
                            </span>
                          )}
                          {stop.status === 'failed' && (
                            <span className="block text-xs text-red-700">No entregado: {stop.note}</span>
                          )}
                          {(stop.has_photo || stop.has_signature) && (
                            <details className="mt-1 text-xs text-stone-600">
                              <summary className="cursor-pointer">Ver prueba de entrega</summary>
                              <span className="mt-1 flex flex-wrap gap-2">
                                {stop.has_photo && (
                                  <ProofImage
                                    path={planProofPath(plan.id, stop.id, 'photo')}
                                    alt={`Foto de ${stop.reference}`}
                                  />
                                )}
                                {stop.has_signature && (
                                  <ProofImage
                                    path={planProofPath(plan.id, stop.id, 'signature')}
                                    alt={`Firma de ${stop.reference}`}
                                  />
                                )}
                              </span>
                            </details>
                          )}
                        </span>
                        <span className="flex flex-col items-end gap-1 text-xs text-stone-500">
                          {stop.arrival}
                          {editable && (
                            <span className="flex gap-1">
                              <button
                                type="button"
                                aria-label={`Subir ${stop.reference}`}
                                disabled={busy || index === 0}
                                onClick={() => change(shiftStop(assignmentOf(plan), stop.shipment_id, -1))}
                                className="rounded border border-stone-300 px-1 disabled:opacity-40"
                              >
                                ↑
                              </button>
                              <button
                                type="button"
                                aria-label={`Bajar ${stop.reference}`}
                                disabled={busy || index === route.stops.length - 1}
                                onClick={() => change(shiftStop(assignmentOf(plan), stop.shipment_id, 1))}
                                className="rounded border border-stone-300 px-1 disabled:opacity-40"
                              >
                                ↓
                              </button>
                              {moveSelect(stop.shipment_id, route.vehicle_id, `Mover ${stop.reference}`)}
                            </span>
                          )}
                        </span>
                      </li>
                    ))}
                  </ol>
                </li>
              ))}
            </ol>

            {plan.unassigned.length > 0 &&
              (editable ? (
                <section aria-label="Sin asignar" className="rounded-lg bg-stone-100 p-3 text-sm text-stone-600">
                  <p>Sin asignar ({plan.unassigned.length})</p>
                  <ul className="mt-2 flex flex-col gap-1">
                    {plan.unassigned.map((u) => (
                      <li key={u.shipment_id} className="flex items-center justify-between gap-2">
                        {u.reference}
                        {moveSelect(u.shipment_id, null, `Asignar ${u.reference}`)}
                      </li>
                    ))}
                  </ul>
                </section>
              ) : (
                <p className="rounded-lg bg-stone-100 p-3 text-sm text-stone-600">
                  Sin asignar ({plan.unassigned.length}): {plan.unassigned.map((u) => u.reference).join(', ')}
                </p>
              ))}
          </section>
        )}
      </aside>
      <main className="min-h-80 flex-1">
        <RouteMap
          depots={plan?.depots ?? []}
          routes={routes}
          stops={stops}
          fitKey={plan ? `${plan.id}:${plan.status}` : undefined}
          describeStop={(id) => references.get(id) ?? id}
          positions={livePositions}
        />
      </main>
    </div>
  )
}
