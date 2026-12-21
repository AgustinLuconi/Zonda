import type { Role } from '../lib/api'

export const ROLE_LABELS: Record<Role, string> = {
  admin: 'Administrador',
  dispatcher: 'Despachante',
  driver: 'Chofer',
}

export function canPlan(role: Role): boolean {
  return role === 'admin' || role === 'dispatcher'
}
