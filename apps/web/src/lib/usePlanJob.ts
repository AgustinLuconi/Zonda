import { useQuery } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { getPlanJob, isJobFinished, type PlanJob } from './api'

/**
 * Sigue un cálculo de plan en segundo plano: consulta cada segundo hasta que termina y entonces
 * llama a onDone con el plan. Mientras tanto el panel se puede seguir usando.
 */
export function usePlanJob(onDone: (planId: string) => void) {
  const [jobId, setJobId] = useState<string | null>(null)
  const notified = useRef<string | null>(null)
  const latest = useRef(onDone)
  useEffect(() => {
    latest.current = onDone
  })

  const job = useQuery({
    queryKey: ['plan-job', jobId],
    queryFn: () => getPlanJob(jobId as string),
    enabled: jobId !== null,
    refetchInterval: (query) => (query.state.data && isJobFinished(query.state.data) ? false : 1000),
  })

  const data = job.data?.id === jobId ? job.data : undefined
  useEffect(() => {
    if (data?.status === 'done' && data.plan_id && notified.current !== data.id) {
      notified.current = data.id
      latest.current(data.plan_id)
    }
  }, [data])

  return {
    start: (started: PlanJob) => setJobId(started.id),
    running: jobId !== null && (!data || !isJobFinished(data)),
    error: data?.status === 'failed' ? data.error : job.error ? job.error.message : null,
  }
}
