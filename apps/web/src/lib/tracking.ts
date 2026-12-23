/** Cuánto hace que el teléfono mandó la posición, en palabras cortas. */
export function positionAge(recordedAt: string, now: Date = new Date()): string {
  const seconds = Math.max(0, Math.round((now.getTime() - new Date(recordedAt).getTime()) / 1000))
  if (seconds < 60) return 'hace menos de un minuto'
  const minutes = Math.round(seconds / 60)
  if (minutes < 60) return minutes === 1 ? 'hace 1 minuto' : `hace ${minutes} minutos`
  const hours = Math.round(minutes / 60)
  return hours === 1 ? 'hace 1 hora' : `hace ${hours} horas`
}

/** Una posición de hace más de 10 minutos se muestra apagada: puede que la app esté cerrada. */
export function isStale(recordedAt: string, now: Date = new Date()): boolean {
  return now.getTime() - new Date(recordedAt).getTime() > 10 * 60 * 1000
}
