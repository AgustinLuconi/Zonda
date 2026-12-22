import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import {
  createDepot,
  createVehicle,
  geocode,
  listDepots,
  listUsers,
  listVehicles,
  setVehicleDriver,
  type LatLon,
} from '../lib/api'
import { parseCoordinate } from '../lib/coords'
import { formatKg } from '../lib/format'

const input = 'mt-1 w-full rounded-lg border border-stone-300 px-2 py-1.5 text-sm text-stone-900'
const label = 'text-xs text-stone-500'

function ErrorText({ error }: { error: Error | null }) {
  if (!error) return null
  return (
    <p role="alert" className="text-sm text-red-700">
      {error.message}
    </p>
  )
}

function DepotForm() {
  const queryClient = useQueryClient()
  const [name, setName] = useState('')
  const [address, setAddress] = useState('')
  const [lat, setLat] = useState('')
  const [lon, setLon] = useState('')

  const save = useMutation({
    mutationFn: async () => {
      const typedLat = parseCoordinate(lat)
      const typedLon = parseCoordinate(lon)
      let location: LatLon
      if (typedLat !== null && typedLon !== null) location = { lat: typedLat, lon: typedLon }
      else if (address.trim()) location = (await geocode(address)).location
      else throw new Error('Poné la dirección o la latitud y longitud')
      return createDepot({ name, address: address.trim() || null, location })
    },
    onSuccess: () => {
      setName('')
      setAddress('')
      setLat('')
      setLon('')
      void queryClient.invalidateQueries({ queryKey: ['depots'] })
    },
  })

  function submit(event: FormEvent) {
    event.preventDefault()
    save.mutate()
  }

  return (
    <form onSubmit={submit} aria-label="Nuevo depósito" className="flex flex-col gap-2 rounded-lg border border-stone-200 p-3">
      <h3 className="text-sm font-medium text-stone-800">Nuevo depósito</h3>
      <label className={label}>
        Nombre
        <input required value={name} onChange={(e) => setName(e.target.value)} className={input} />
      </label>
      <label className={label}>
        Dirección (con el departamento, por ejemplo «Belgrano 450, Godoy Cruz»)
        <input value={address} onChange={(e) => setAddress(e.target.value)} className={input} />
      </label>
      <div className="grid grid-cols-2 gap-2">
        <label className={label}>
          Latitud (opcional)
          <input inputMode="decimal" value={lat} onChange={(e) => setLat(e.target.value)} className={input} />
        </label>
        <label className={label}>
          Longitud (opcional)
          <input inputMode="decimal" value={lon} onChange={(e) => setLon(e.target.value)} className={input} />
        </label>
      </div>
      <ErrorText error={save.error} />
      <button
        type="submit"
        disabled={save.isPending}
        className="self-start rounded-lg bg-zonda-600 px-3 py-1.5 text-sm font-semibold text-white hover:bg-zonda-700 disabled:opacity-70"
      >
        {save.isPending ? 'Guardando…' : 'Guardar depósito'}
      </button>
    </form>
  )
}

function VehicleForm({ depots }: { depots: { id: string; name: string }[] }) {
  const queryClient = useQueryClient()
  const [name, setName] = useState('')
  const [plate, setPlate] = useState('')
  const [capacity, setCapacity] = useState('')
  const [depotId, setDepotId] = useState('')
  const [start, setStart] = useState('08:00')
  const [end, setEnd] = useState('18:00')

  const save = useMutation({
    mutationFn: () => {
      const capacityKg = parseCoordinate(capacity)
      if (capacityKg === null || capacityKg <= 0) throw new Error('La capacidad tiene que ser mayor a cero')
      return createVehicle({
        name,
        plate: plate.trim() || null,
        depot_id: depotId || depots[0].id,
        capacity_kg: capacityKg,
        shift: { start, end },
      })
    },
    onSuccess: () => {
      setName('')
      setPlate('')
      setCapacity('')
      void queryClient.invalidateQueries({ queryKey: ['vehicles'] })
    },
  })

  if (depots.length === 0) {
    return <p className="text-sm text-stone-500">Para cargar un vehículo, primero cargá un depósito.</p>
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        save.mutate()
      }}
      aria-label="Nuevo vehículo"
      className="flex flex-col gap-2 rounded-lg border border-stone-200 p-3"
    >
      <h3 className="text-sm font-medium text-stone-800">Nuevo vehículo</h3>
      <div className="grid grid-cols-2 gap-2">
        <label className={label}>
          Nombre
          <input required value={name} onChange={(e) => setName(e.target.value)} className={input} />
        </label>
        <label className={label}>
          Patente (opcional)
          <input value={plate} onChange={(e) => setPlate(e.target.value)} className={input} />
        </label>
        <label className={label}>
          Capacidad (kg)
          <input required inputMode="decimal" value={capacity} onChange={(e) => setCapacity(e.target.value)} className={input} />
        </label>
        <label className={label}>
          Depósito
          <select value={depotId || depots[0].id} onChange={(e) => setDepotId(e.target.value)} className={input}>
            {depots.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name}
              </option>
            ))}
          </select>
        </label>
        <label className={label}>
          Sale a las
          <input type="time" required value={start} onChange={(e) => setStart(e.target.value)} className={input} />
        </label>
        <label className={label}>
          Vuelve a las
          <input type="time" required value={end} onChange={(e) => setEnd(e.target.value)} className={input} />
        </label>
      </div>
      <ErrorText error={save.error} />
      <button
        type="submit"
        disabled={save.isPending}
        className="self-start rounded-lg bg-zonda-600 px-3 py-1.5 text-sm font-semibold text-white hover:bg-zonda-700 disabled:opacity-70"
      >
        {save.isPending ? 'Guardando…' : 'Guardar vehículo'}
      </button>
    </form>
  )
}

/** Depósitos y vehículos. Todos los ven; solo un administrador los carga. */
export function FleetPage({ canEdit }: { canEdit: boolean }) {
  const queryClient = useQueryClient()
  const depots = useQuery({ queryKey: ['depots'], queryFn: listDepots })
  const vehicles = useQuery({ queryKey: ['vehicles'], queryFn: listVehicles })
  // La lista de usuarios es solo para administradores: los demás ven la flota sin choferes.
  const users = useQuery({ queryKey: ['users'], queryFn: listUsers, enabled: canEdit })
  const drivers = (users.data ?? []).filter((u) => u.role === 'driver' && u.is_active)
  const assign = useMutation({
    mutationFn: ({ vehicleId, driverId }: { vehicleId: string; driverId: string | null }) =>
      setVehicleDriver(vehicleId, driverId),
    onSettled: () => void queryClient.invalidateQueries({ queryKey: ['vehicles'] }),
  })
  const depotName = (id: string) => depots.data?.find((d) => d.id === id)?.name ?? '—'

  return (
    <div className="grid flex-1 gap-6 overflow-y-auto p-5 md:grid-cols-2">
      <section aria-label="Depósitos" className="flex flex-col gap-3">
        <h2 className="text-lg font-semibold text-stone-900">Depósitos</h2>
        {depots.data?.length === 0 && <p className="text-sm text-stone-500">Todavía no hay depósitos.</p>}
        <ul className="flex flex-col gap-2">
          {depots.data?.map((d) => (
            <li key={d.id} className="rounded-lg border border-stone-200 p-3 text-sm">
              <span className="font-medium text-stone-900">{d.name}</span>
              <span className="block text-xs text-stone-500">
                {d.address ?? `${d.location.lat.toFixed(5)}, ${d.location.lon.toFixed(5)}`}
              </span>
            </li>
          ))}
        </ul>
        {canEdit && <DepotForm />}
      </section>

      <section aria-label="Vehículos" className="flex flex-col gap-3">
        <h2 className="text-lg font-semibold text-stone-900">Vehículos</h2>
        {vehicles.data?.length === 0 && <p className="text-sm text-stone-500">Todavía no hay vehículos.</p>}
        <ul className="flex flex-col gap-2">
          {vehicles.data?.map((v) => (
            <li key={v.id} className="rounded-lg border border-stone-200 p-3 text-sm">
              <span className="font-medium text-stone-900">{v.name}</span>
              {v.plate && <span className="text-stone-500"> · {v.plate}</span>}
              <span className="block text-xs text-stone-500">
                {formatKg(v.capacity_kg)} · {depotName(v.depot_id)} · {v.shift.start} a {v.shift.end}
              </span>
              {canEdit && (
                <label className="mt-2 flex items-center gap-2 text-xs text-stone-500">
                  Chofer
                  <select
                    aria-label={`Chofer de ${v.name}`}
                    disabled={assign.isPending}
                    value={v.driver_id ?? ''}
                    onChange={(e) => assign.mutate({ vehicleId: v.id, driverId: e.target.value || null })}
                    className="rounded border border-stone-300 bg-white px-1 py-0.5 text-xs text-stone-700"
                  >
                    <option value="">Sin chofer</option>
                    {drivers.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.full_name}
                      </option>
                    ))}
                  </select>
                </label>
              )}
            </li>
          ))}
        </ul>
        <ErrorText error={assign.error} />
        {canEdit && drivers.length === 0 && users.isSuccess && (
          <p className="text-xs text-stone-500">Para asignar choferes, primero creá usuarios con rol Chofer en Usuarios.</p>
        )}
        {canEdit && <VehicleForm depots={depots.data ?? []} />}
      </section>
    </div>
  )
}
