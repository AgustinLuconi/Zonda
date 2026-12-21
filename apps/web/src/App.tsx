import { useMutation } from '@tanstack/react-query'
import { useMemo } from 'react'
import { PlanSidebar } from './components/PlanSidebar'
import { RouteMap } from './components/RouteMap'
import { previewPlan } from './lib/api'
import { demoRequest } from './lib/demo'

export default function App() {
  const request = useMemo(() => demoRequest(), [])
  const optimize = useMutation({ mutationFn: previewPlan })

  return (
    <div className="flex h-full flex-col md:flex-row">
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
