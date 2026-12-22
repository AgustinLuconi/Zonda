import { useMutation } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { useAuth } from './auth/AuthContext'
import { canEditFleet, canPlan } from './auth/roles'
import { DriverPage } from './components/DriverPage'
import { FleetPage } from './components/FleetPage'
import { LoginPage } from './components/LoginPage'
import { PlanSidebar } from './components/PlanSidebar'
import { PlansPage } from './components/PlansPage'
import { RouteMap } from './components/RouteMap'
import { ShipmentsPage } from './components/ShipmentsPage'
import { UserBar } from './components/UserBar'
import { UsersPage } from './components/UsersPage'
import type { User } from './lib/api'
import { previewPlan } from './lib/api'
import { demoRequest } from './lib/demo'
import { routeLines, stopPoints } from './lib/geojson'

function Planner() {
  const request = useMemo(() => demoRequest(), [])
  const optimize = useMutation({ mutationFn: previewPlan })
  const plan = optimize.data ?? null
  const routes = useMemo(
    () => (plan ? routeLines(plan, request.depots[0]) : { type: 'FeatureCollection' as const, features: [] }),
    [plan, request],
  )
  const stops = useMemo(() => stopPoints(request.shipments, plan), [plan, request])

  return (
    <div className="flex min-h-0 flex-1 flex-col md:flex-row">
      <PlanSidebar
        vehicles={request.vehicles}
        shipmentCount={request.shipments.length}
        plan={optimize.data ?? null}
        loading={optimize.isPending}
        error={optimize.error?.message ?? null}
        onOptimize={() => optimize.mutate(request)}
      />
      <main className="min-h-80 flex-1">
        <RouteMap
          depots={request.depots}
          routes={routes}
          stops={stops}
        />
      </main>
    </div>
  )
}

type View = 'shipments' | 'plans' | 'fleet' | 'users' | 'demo'

const VIEWS: { id: View; label: string }[] = [
  { id: 'shipments', label: 'Envíos' },
  { id: 'plans', label: 'Planes' },
  { id: 'fleet', label: 'Flota' },
  { id: 'users', label: 'Usuarios' },
  { id: 'demo', label: 'Demo' },
]

function StaffArea({ user }: { user: User }) {
  const [view, setView] = useState<View>('shipments')
  return (
    <>
      <nav className="flex gap-1 border-b border-stone-200 bg-white px-4" aria-label="Secciones">
        {VIEWS.filter((v) => v.id !== 'users' || canEditFleet(user.role)).map((v) => (
          <button
            key={v.id}
            type="button"
            onClick={() => setView(v.id)}
            aria-current={view === v.id ? 'page' : undefined}
            className={`border-b-2 px-3 py-2 text-sm ${
              view === v.id ? 'border-zonda-600 font-medium text-zonda-700' : 'border-transparent text-stone-500'
            }`}
          >
            {v.label}
          </button>
        ))}
      </nav>
      {view === 'shipments' && <ShipmentsPage />}
      {view === 'plans' && <PlansPage />}
      {view === 'fleet' && <FleetPage canEdit={canEditFleet(user.role)} />}
      {view === 'users' && <UsersPage me={user} />}
      {view === 'demo' && <Planner />}
    </>
  )
}

export default function App() {
  const { user, checking, login, logout } = useAuth()

  if (checking) {
    return <div className="flex h-full items-center justify-center text-stone-500">Cargando…</div>
  }
  if (!user) return <LoginPage onLogin={login} />

  return (
    <div className="flex h-full flex-col">
      <UserBar user={user} onLogout={logout} />
      {canPlan(user.role) ? (
        <StaffArea user={user} />
      ) : (
        <DriverPage />
      )}
    </div>
  )
}
