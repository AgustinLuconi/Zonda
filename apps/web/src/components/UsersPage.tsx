import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { ROLE_LABELS } from '../auth/roles'
import { createUser, listUsers, updateUser, type Role, type User } from '../lib/api'

const input = 'mt-1 w-full rounded-lg border border-stone-300 px-2 py-1.5 text-sm text-stone-900'
const label = 'text-xs text-stone-500'

/** Usuarios del sistema. Solo para administradores. */
export function UsersPage({ me }: { me: User }) {
  const queryClient = useQueryClient()
  const users = useQuery({ queryKey: ['users'], queryFn: listUsers })
  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [role, setRole] = useState<Role>('driver')
  const [password, setPassword] = useState('')

  const refresh = () => void queryClient.invalidateQueries({ queryKey: ['users'] })
  const create = useMutation({
    mutationFn: () => createUser({ full_name: fullName, email, role, password }),
    onSuccess: () => {
      setFullName('')
      setEmail('')
      setPassword('')
      refresh()
    },
  })
  const toggle = useMutation({
    mutationFn: (u: User) => updateUser(u.id, { is_active: !u.is_active }),
    onSuccess: refresh,
  })

  return (
    <div className="grid flex-1 gap-6 overflow-y-auto p-5 md:grid-cols-2">
      <section aria-label="Usuarios" className="flex flex-col gap-2">
        <h2 className="text-lg font-semibold text-stone-900">Usuarios</h2>
        {toggle.error && (
          <p role="alert" className="text-sm text-red-700">
            {toggle.error.message}
          </p>
        )}
        <ul className="flex flex-col gap-2">
          {users.data?.map((u) => (
            <li key={u.id} className="flex items-center gap-3 rounded-lg border border-stone-200 p-3 text-sm">
              <span className="flex-1">
                <span className={`font-medium ${u.is_active ? 'text-stone-900' : 'text-stone-400 line-through'}`}>
                  {u.full_name}
                </span>
                <span className="block text-xs text-stone-500">
                  {u.email} · {ROLE_LABELS[u.role]}
                </span>
              </span>
              {u.id !== me.id && (
                <button
                  type="button"
                  disabled={toggle.isPending}
                  onClick={() => toggle.mutate(u)}
                  className="rounded-md border border-stone-300 px-2 py-1 text-xs text-stone-700 hover:bg-stone-50"
                >
                  {u.is_active ? 'Desactivar' : 'Activar'}
                </button>
              )}
            </li>
          ))}
        </ul>
      </section>

      <form
        aria-label="Nuevo usuario"
        onSubmit={(event) => {
          event.preventDefault()
          create.mutate()
        }}
        className="flex flex-col gap-2 self-start rounded-lg border border-stone-200 p-3"
      >
        <h3 className="text-sm font-medium text-stone-800">Nuevo usuario</h3>
        <label className={label}>
          Nombre y apellido
          <input required value={fullName} onChange={(e) => setFullName(e.target.value)} className={input} />
        </label>
        <label className={label}>
          Email
          <input required type="email" value={email} onChange={(e) => setEmail(e.target.value)} className={input} />
        </label>
        <label className={label}>
          Rol
          <select value={role} onChange={(e) => setRole(e.target.value as Role)} className={input}>
            {(Object.keys(ROLE_LABELS) as Role[]).map((r) => (
              <option key={r} value={r}>
                {ROLE_LABELS[r]}
              </option>
            ))}
          </select>
        </label>
        <label className={label}>
          Contraseña inicial (mínimo 10 caracteres; pasásela a la persona)
          <input
            required
            type="password"
            autoComplete="new-password"
            minLength={10}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className={input}
          />
        </label>
        {create.error && (
          <p role="alert" className="text-sm text-red-700">
            {create.error.message}
          </p>
        )}
        <button
          type="submit"
          disabled={create.isPending}
          className="self-start rounded-lg bg-zonda-600 px-3 py-1.5 text-sm font-semibold text-white hover:bg-zonda-700 disabled:opacity-70"
        >
          {create.isPending ? 'Guardando…' : 'Crear usuario'}
        </button>
      </form>
    </div>
  )
}
