import type { Plan, PreviewVehicle } from '../lib/api'
import { formatDuration, formatKg, formatKm, routeColor } from '../lib/format'

interface Props {
  vehicles: PreviewVehicle[]
  shipmentCount: number
  plan: Plan | null
  loading: boolean
  error: string | null
  onOptimize: () => void
}

export function PlanSidebar({ vehicles, shipmentCount, plan, loading, error, onOptimize }: Props) {
  const vehicleName = (id: string) => vehicles.find((v) => v.id === id)?.name ?? id

  return (
    <aside className="flex h-full w-full flex-col gap-5 overflow-y-auto border-r border-stone-200 bg-white p-5 md:w-96">
      <header>
        <p className="text-xs font-semibold tracking-widest text-zonda-600 uppercase">Zonda</p>
        <h1 className="mt-1 text-xl font-semibold text-stone-900">Planificación del día</h1>
        <p className="mt-1 text-sm text-stone-500">
          {shipmentCount} envíos y {vehicles.length} vehículos de prueba en el Gran Mendoza.
        </p>
      </header>

      <button
        type="button"
        onClick={onOptimize}
        disabled={loading}
        className="rounded-lg bg-zonda-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-zonda-700 disabled:cursor-wait disabled:opacity-70"
      >
        {loading ? 'Optimizando…' : plan ? 'Volver a optimizar' : 'Optimizar rutas'}
      </button>

      {error && (
        <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          No se pudo optimizar: {error}
        </p>
      )}

      {plan && (
        <section className="flex flex-col gap-4">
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

          <ul className="flex flex-col gap-2">
            {plan.routes.map((route, i) => (
              <li key={route.vehicle_id} className="rounded-lg border border-stone-200 p-3">
                <div className="flex items-center gap-2">
                  <span className="h-3 w-3 rounded-full" style={{ backgroundColor: routeColor(i) }} />
                  <span className="font-medium text-stone-900">{vehicleName(route.vehicle_id)}</span>
                  <span className="ml-auto text-xs text-stone-500">
                    {route.start} a {route.end}
                  </span>
                </div>
                <p className="mt-1 text-sm text-stone-600">
                  {route.stops.length} paradas · {formatKm(route.distance_m)} · {formatKg(route.load_kg)}
                </p>
              </li>
            ))}
          </ul>

          {plan.unassigned.length > 0 && (
            <p className="rounded-lg bg-stone-100 p-3 text-sm text-stone-600">
              Sin asignar ({plan.unassigned.length}): {plan.unassigned.join(', ')}
            </p>
          )}

          <p className="text-xs text-stone-400">Motor: {plan.engine}</p>
        </section>
      )}
    </aside>
  )
}
