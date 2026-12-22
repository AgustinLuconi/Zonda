import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import {
  driverProofPath,
  markDelivered,
  markFailed,
  myRoute,
  resetStop,
  type DriverDay,
  type DriverStop,
} from '../lib/api'
import { shrinkImage } from '../lib/images'
import { formatKg, formatKm } from '../lib/format'
import { driverRouteLine, driverStopPoints } from '../lib/geojson'
import { ProofImage } from './ProofImage'
import { RouteMap } from './RouteMap'
import { SignaturePad } from './SignaturePad'

const STATUS = {
  pending: { label: 'Pendiente', className: 'bg-stone-100 text-stone-600' },
  delivered: { label: 'Entregado', className: 'bg-emerald-100 text-emerald-800' },
  failed: { label: 'No entregado', className: 'bg-red-100 text-red-700' },
} as const

/** Abre la navegación en Google Maps (o la app de mapas del teléfono) hasta la parada. */
function directionsUrl(stop: DriverStop): string {
  return `https://www.google.com/maps/dir/?api=1&destination=${stop.location.lat},${stop.location.lon}`
}

function StopCard({ stop, next }: { stop: DriverStop; next: boolean }) {
  const queryClient = useQueryClient()
  const [reason, setReason] = useState('')
  const [asking, setAsking] = useState(false)
  const [delivering, setDelivering] = useState(false)
  const [receivedBy, setReceivedBy] = useState('')
  const [photo, setPhoto] = useState<File | null>(null)
  const [signature, setSignature] = useState<Blob | null>(null)

  const update = (changed: DriverStop) => {
    queryClient.setQueryData<DriverDay>(['driver-route'], (day) =>
      day?.route
        ? { ...day, route: { ...day.route, stops: day.route.stops.map((s) => (s.id === changed.id ? changed : s)) } }
        : day,
    )
    setAsking(false)
    setReason('')
    setDelivering(false)
    setReceivedBy('')
    setPhoto(null)
    setSignature(null)
  }
  const deliver = useMutation({
    mutationFn: async () =>
      markDelivered(stop.id, { receivedBy, signature, photo: photo ? await shrinkImage(photo) : null }),
    onSuccess: update,
  })
  const fail = useMutation({ mutationFn: () => markFailed(stop.id, reason), onSuccess: update })
  const undo = useMutation({ mutationFn: () => resetStop(stop.id), onSuccess: update })
  const busy = deliver.isPending || fail.isPending || undo.isPending
  const error = deliver.error ?? fail.error ?? undo.error
  const status = STATUS[stop.status]

  return (
    <li
      aria-label={`Parada ${stop.sequence}: ${stop.reference}`}
      className={`rounded-xl border p-4 ${next ? 'border-zonda-600 shadow-sm' : 'border-stone-200'}`}
    >
      <div className="flex items-start gap-3">
        <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-zonda-600 text-sm font-semibold text-white">
          {stop.sequence}
        </span>
        <div className="flex-1">
          <p className="font-medium text-stone-900">{stop.recipient_name}</p>
          <p className="text-sm text-stone-600">{stop.address}</p>
          <p className="mt-1 text-xs text-stone-500">
            {stop.reference} · llegada estimada {stop.arrival}
            {stop.time_window && ` · recibe de ${stop.time_window.start} a ${stop.time_window.end}`}
            {stop.weight_kg > 0 && ` · ${formatKg(stop.weight_kg)}`}
          </p>
          {stop.note && <p className="mt-1 text-xs text-red-700">Motivo: {stop.note}</p>}
          {stop.received_by && <p className="mt-1 text-xs text-emerald-800">Recibió: {stop.received_by}</p>}
        </div>
        <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${status.className}`}>{status.label}</span>
      </div>

      {stop.status === 'pending' ? (
        <div className="mt-3 flex flex-wrap gap-2">
          <a
            href={directionsUrl(stop)}
            target="_blank"
            rel="noreferrer"
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm text-stone-700"
          >
            Cómo llegar
          </a>
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              setDelivering((v) => !v)
              setAsking(false)
            }}
            className="rounded-lg bg-emerald-600 px-3 py-2 text-sm font-semibold text-white disabled:opacity-70"
          >
            Entregado
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              setAsking((v) => !v)
              setDelivering(false)
            }}
            className="rounded-lg border border-red-300 px-3 py-2 text-sm text-red-700 disabled:opacity-70"
          >
            No se pudo entregar
          </button>
        </div>
      ) : (
        <button
          type="button"
          disabled={busy}
          onClick={() => undo.mutate()}
          className="mt-3 text-sm text-stone-500 underline"
        >
          Deshacer
        </button>
      )}

      {stop.status !== 'pending' && (stop.has_photo || stop.has_signature) && (
        <div className="mt-3 flex flex-wrap gap-3">
          {stop.has_photo && <ProofImage path={driverProofPath(stop.id, 'photo')} alt={`Foto de ${stop.reference}`} />}
          {stop.has_signature && (
            <ProofImage path={driverProofPath(stop.id, 'signature')} alt={`Firma de ${stop.reference}`} />
          )}
        </div>
      )}

      {delivering && stop.status === 'pending' && (
        <form
          aria-label={`Entrega de ${stop.reference}`}
          className="mt-3 flex flex-col gap-3 rounded-lg bg-stone-50 p-3"
          onSubmit={(event) => {
            event.preventDefault()
            deliver.mutate()
          }}
        >
          <label className="text-xs text-stone-500">
            Quién recibió (opcional)
            <input
              value={receivedBy}
              maxLength={120}
              onChange={(e) => setReceivedBy(e.target.value)}
              className="mt-1 w-full rounded-lg border border-stone-300 px-2 py-2 text-sm text-stone-900"
            />
          </label>
          <label className="text-xs text-stone-500">
            Foto (opcional)
            <input
              type="file"
              accept="image/*"
              capture="environment"
              onChange={(e) => setPhoto(e.target.files?.[0] ?? null)}
              className="mt-1 block w-full text-sm text-stone-700"
            />
          </label>
          <SignaturePad onChange={setSignature} />
          <button
            type="submit"
            disabled={busy}
            className="rounded-lg bg-emerald-600 px-3 py-2 text-sm font-semibold text-white disabled:opacity-70"
          >
            {deliver.isPending ? 'Guardando…' : 'Confirmar entrega'}
          </button>
        </form>
      )}

      {asking && stop.status === 'pending' && (
        <form
          className="mt-3 flex gap-2"
          onSubmit={(event) => {
            event.preventDefault()
            fail.mutate()
          }}
        >
          <input
            required
            aria-label={`Motivo de ${stop.reference}`}
            placeholder="Motivo (por ejemplo: no había nadie)"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            maxLength={255}
            className="flex-1 rounded-lg border border-stone-300 px-2 py-2 text-sm"
          />
          <button type="submit" disabled={busy} className="rounded-lg bg-red-600 px-3 py-2 text-sm font-semibold text-white">
            Guardar
          </button>
        </form>
      )}
      {error && (
        <p role="alert" className="mt-2 text-sm text-red-700">
          {error.message}
        </p>
      )}
    </li>
  )
}

/** Lo que ve el chofer: su ruta confirmada del día, parada por parada. */
export function DriverPage() {
  const day = useQuery({ queryKey: ['driver-route'], queryFn: () => myRoute() })
  const route = day.data?.route ?? null
  const routes = useMemo(() => driverRouteLine(route), [route])
  const stops = useMemo(() => driverStopPoints(route), [route])
  const depots = useMemo(
    () => (route ? [{ id: 'deposito', name: route.depot_name, location: route.depot }] : []),
    [route],
  )

  if (day.isPending) return <p className="p-6 text-stone-500">Cargando tu ruta…</p>
  if (day.error) return <p className="p-6 text-red-700">No se pudo cargar tu ruta: {day.error.message}</p>
  if (!day.data.vehicle_name) {
    return <p className="p-6 text-stone-600">Todavía no tenés un vehículo asignado. Avisale al despacho.</p>
  }
  if (!route) {
    return (
      <p className="p-6 text-stone-600">
        Hoy no tenés una ruta confirmada para {day.data.vehicle_name}. Cuando el despacho confirme el plan, aparece acá.
      </p>
    )
  }

  const done = route.stops.filter((s) => s.status !== 'pending').length
  const nextId = route.stops.find((s) => s.status === 'pending')?.id

  return (
    <div className="flex min-h-0 flex-1 flex-col md:flex-row">
      <section aria-label="Tu ruta" className="flex flex-col gap-4 overflow-y-auto p-4 md:w-[28rem]">
        <header>
          <h1 className="text-xl font-semibold text-stone-900">Tu ruta de hoy</h1>
          <p className="text-sm text-stone-500">
            {route.vehicle_name} · sale de {route.depot_name} a las {route.start} · vuelve a las {route.end} ·{' '}
            {formatKm(route.distance_m)}
          </p>
          <p className="mt-2 text-sm font-medium text-stone-800">
            {done} de {route.stops.length} paradas hechas
          </p>
        </header>
        <ol className="flex flex-col gap-3">
          {route.stops.map((stop) => (
            <StopCard key={stop.id} stop={stop} next={stop.id === nextId} />
          ))}
        </ol>
      </section>
      <main className="min-h-72 flex-1">
        <RouteMap depots={depots} routes={routes} stops={stops} fitKey={route.plan_name} />
      </main>
    </div>
  )
}
