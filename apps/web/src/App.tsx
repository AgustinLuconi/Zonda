import { useMutation } from '@tanstack/react-query'
import { useMemo } from 'react'
import { useAuth } from './auth/AuthContext'
import { canPlan } from './auth/roles'
import { LoginPage } from './components/LoginPage'
import { PlanSidebar } from './components/PlanSidebar'
import { RouteMap } from './components/RouteMap'
import { UserBar } from './components/UserBar'
import { previewPlan } from './lib/api'
import { demoRequest } from './lib/demo'

function Planner() {
  const request = useMemo(() => demoRequest(), [])
  const optimize = useMutation({ mutationFn: previewPlan })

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
        <RouteMap depot={request.depots[0]} shipments={request.shipments} plan={optimize.data ?? null} />
      </main>
    </div>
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
        <Planner />
      ) : (
        <p className="p-6 text-stone-600">La vista del chofer con sus paradas del día llega en el próximo paso.</p>
      )}
    </div>
  )
}
