import type { Role } from '../lib/api'

export const ROLE_LABELS: Record<Role, string> = {
  admin: 'Administrador',
  dispatcher: 'Despachante',
  driver: 'Chofer',
}

export function canPlan(role: Role): boolean {
  return role === 'admin' || role === 'dispatcher'
}

/** Cargar o borrar depósitos y vehículos. */
export function canEditFleet(role: Role): boolean {
  return role === 'admin'
}
