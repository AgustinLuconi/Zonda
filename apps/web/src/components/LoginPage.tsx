import { useState, type FormEvent } from 'react'
import { ApiError } from '../lib/api'

interface Props {
  onLogin: (email: string, password: string) => Promise<void>
}

export function LoginPage({ onLogin }: Props) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [sending, setSending] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)
    setSending(true)
    try {
      await onLogin(email, password)
    } catch (err) {
      setError(
        err instanceof ApiError && err.status === 401
          ? 'Email o contraseña incorrectos.'
          : 'No se pudo conectar con el servidor. Probá de nuevo.',
      )
    } finally {
      setSending(false)
    }
  }

  return (
    <div className="flex min-h-full items-center justify-center bg-stone-100 p-4">
      <form onSubmit={handleSubmit} className="w-full max-w-sm rounded-2xl bg-white p-8 shadow-sm">
        <p className="text-xs font-semibold tracking-widest text-zonda-600 uppercase">Zonda</p>
        <h1 className="mt-1 text-2xl font-semibold text-stone-900">Ingresar</h1>

        <label className="mt-6 block text-sm font-medium text-stone-700" htmlFor="email">
          Email
        </label>
        <input
          id="email"
          type="email"
          autoComplete="username"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          className="mt-1 w-full rounded-lg border border-stone-300 px-3 py-2 focus:border-zonda-500 focus:outline-none"
        />

        <label className="mt-4 block text-sm font-medium text-stone-700" htmlFor="password">
          Contraseña
        </label>
        <input
          id="password"
          type="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          className="mt-1 w-full rounded-lg border border-stone-300 px-3 py-2 focus:border-zonda-500 focus:outline-none"
        />

        {error && (
          <p role="alert" className="mt-4 text-sm text-red-700">
            {error}
          </p>
        )}

        <button
          type="submit"
          disabled={sending}
          className="mt-6 w-full rounded-lg bg-zonda-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-zonda-700 disabled:opacity-70"
        >
          {sending ? 'Ingresando…' : 'Ingresar'}
        </button>
      </form>
    </div>
  )
}
