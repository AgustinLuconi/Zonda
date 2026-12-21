import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState, type ChangeEvent } from 'react'
import {
  downloadTemplate,
  importShipments,
  listShipments,
  updateShipmentLocation,
  type ImportResult,
  type LatLon,
  type ShipmentStatus,
} from '../lib/api'
import { formatKg } from '../lib/format'
import { ImportSummary } from './ImportSummary'
import { ShipmentsMap } from './ShipmentsMap'

const STATUS_LABELS: Record<ShipmentStatus, string> = {
  pending: 'Pendiente',
  planned: 'Planificado',
  delivered: 'Entregado',
  failed: 'No entregado',
  cancelled: 'Cancelado',
}

export function ShipmentsPage() {
  const queryClient = useQueryClient()
  const input = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [result, setResult] = useState<ImportResult | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(null)

  const shipments = useQuery({ queryKey: ['shipments'], queryFn: listShipments })

  const validate = useMutation({
    mutationFn: (f: File) => importShipments(f, true),
    onSuccess: setResult,
  })
  const save = useMutation({
    mutationFn: (f: File) => importShipments(f, false),
    onSuccess: (r) => {
      setResult(r)
      void queryClient.invalidateQueries({ queryKey: ['shipments'] })
    },
  })

  const move = useMutation({
    mutationFn: ({ id, location }: { id: string; location: LatLon }) => updateShipmentLocation(id, location),
    onSettled: () => void queryClient.invalidateQueries({ queryKey: ['shipments'] }),
  })

  function reset() {
    setFile(null)
    setResult(null)
    validate.reset()
    save.reset()
    if (input.current) input.current.value = ''
  }

  function handleFile(event: ChangeEvent<HTMLInputElement>) {
    const chosen = event.target.files?.[0]
    if (!chosen) return
    setFile(chosen)
    setResult(null)
    validate.mutate(chosen)
  }

  async function handleTemplate() {
    const blob = await downloadTemplate()
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = 'zonda-envios.csv'
    link.click()
    URL.revokeObjectURL(url)
  }

  const error = validate.error ?? save.error ?? move.error
  const selected = shipments.data?.find((s) => s.id === selectedId)

  return (
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-5 overflow-y-auto p-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-stone-900">Envíos</h1>
          <p className="text-sm text-stone-500">Cargá los envíos del día desde una planilla CSV.</p>
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => void handleTemplate()}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm text-stone-700 hover:bg-stone-50"
          >
            Descargar planilla de ejemplo
          </button>
          <label className="cursor-pointer rounded-lg bg-zonda-600 px-3 py-2 text-sm font-semibold text-white hover:bg-zonda-700">
            {validate.isPending ? 'Revisando…' : 'Subir CSV'}
            <input ref={input} type="file" accept=".csv,text/csv" className="sr-only" onChange={handleFile} />
          </label>
        </div>
      </header>

      {error && (
        <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {error.message}
        </p>
      )}

      {result && file && (
        <ImportSummary
          result={result}
          fileName={file.name}
          importing={save.isPending}
          onConfirm={() => save.mutate(file)}
          onCancel={reset}
        />
      )}

      <div className="grid gap-5 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <section className="overflow-x-auto rounded-lg border border-stone-200 bg-white">
          <table className="w-full text-left text-sm">
            <thead className="bg-stone-50 text-xs text-stone-500 uppercase">
              <tr>
                <th className="px-3 py-2">Referencia</th>
                <th className="px-3 py-2">Destinatario</th>
                <th className="px-3 py-2">Dirección</th>
                <th className="px-3 py-2">Peso</th>
                <th className="px-3 py-2">Horario</th>
                <th className="px-3 py-2">Estado</th>
              </tr>
            </thead>
            <tbody>
              {shipments.data?.map((s) => (
                <tr
                  key={s.id}
                  onClick={() => setSelectedId(s.id)}
                  aria-selected={s.id === selectedId}
                  className={`cursor-pointer border-t border-stone-100 ${
                    s.id === selectedId ? 'bg-zonda-50' : 'hover:bg-stone-50'
                  }`}
                >
                  <td className="px-3 py-2 font-medium text-stone-900">{s.reference}</td>
                  <td className="px-3 py-2">{s.recipient_name}</td>
                  <td className="px-3 py-2 text-stone-600">
                    {s.address}
                    {s.location_source === 'geocoded' && (
                      <span className="ml-2 rounded bg-amber-100 px-1.5 py-0.5 text-xs text-amber-800">aproximada</span>
                    )}
                  </td>
                  <td className="px-3 py-2">{formatKg(s.weight_kg)}</td>
                  <td className="px-3 py-2">{s.time_window ? `${s.time_window.start} a ${s.time_window.end}` : '—'}</td>
                  <td className="px-3 py-2">{STATUS_LABELS[s.status]}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {shipments.isSuccess && shipments.data.length === 0 && (
            <p className="p-6 text-center text-sm text-stone-500">Todavía no hay envíos cargados.</p>
          )}
          {shipments.isPending && <p className="p-6 text-center text-sm text-stone-500">Cargando envíos…</p>}
        </section>

        <section className="flex flex-col gap-2">
          <p className="text-sm text-stone-600">
            {selected
              ? `Arrastrá el punto de ${selected.reference} para corregir su ubicación.`
              : 'Elegí un envío de la lista o del mapa para ver y corregir su ubicación.'}
            {move.isPending && ' Guardando…'}
          </p>
          <div className="h-[28rem] overflow-hidden rounded-lg border border-stone-200">
            <ShipmentsMap
              shipments={shipments.data ?? []}
              selectedId={selectedId}
              onSelect={setSelectedId}
              onMove={(id, location) => move.mutate({ id, location })}
            />
          </div>
          <p className="text-xs text-stone-500">
            En ámbar, los envíos ubicados a partir de la dirección: conviene revisarlos.
          </p>
        </section>
      </div>
    </div>
  )
}
