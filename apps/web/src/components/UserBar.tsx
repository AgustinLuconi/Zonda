import { ROLE_LABELS } from '../auth/roles'
import type { User } from '../lib/api'

export function UserBar({ user, onLogout }: { user: User; onLogout: () => void }) {
  return (
    <div className="flex items-center justify-between gap-3 border-b border-stone-200 bg-white px-5 py-3 text-sm">
      <span className="font-semibold text-zonda-600">Zonda</span>
      <div className="flex items-center gap-3">
        <span className="text-stone-700">
          {user.full_name} · <span className="text-stone-500">{ROLE_LABELS[user.role]}</span>
        </span>
        <button
          type="button"
          onClick={onLogout}
          className="rounded-md border border-stone-300 px-3 py-1 text-stone-700 hover:bg-stone-50"
        >
          Salir
        </button>
      </div>
    </div>
  )
}
