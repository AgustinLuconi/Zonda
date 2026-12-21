export function formatKm(meters: number): string {
  return `${(meters / 1000).toLocaleString('es-AR', { maximumFractionDigits: 1 })} km`
}

export function formatDuration(seconds: number): string {
  const minutes = Math.round(seconds / 60)
  const hours = Math.floor(minutes / 60)
  const rest = minutes % 60
  if (hours === 0) return `${rest} min`
  return rest === 0 ? `${hours} h` : `${hours} h ${rest} min`
}

export function formatKg(kg: number): string {
  return `${kg.toLocaleString('es-AR', { maximumFractionDigits: 1 })} kg`
}

const ROUTE_COLORS = ['#b45309', '#0f766e', '#4338ca', '#be123c', '#15803d', '#7e22ce', '#0369a1']

export function routeColor(index: number): string {
  return ROUTE_COLORS[index % ROUTE_COLORS.length]
}

export const UNASSIGNED_COLOR = '#9ca3af'
