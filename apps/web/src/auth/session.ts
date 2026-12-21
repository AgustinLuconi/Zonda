// El token se guarda en sessionStorage: dura mientras la pestaña esté abierta y no queda
// guardado en el equipo al cerrarla. Se descarta solo cuando vence (lo dice la API con un 401).
const KEY = 'zonda.token'

export function loadToken(): string | null {
  return sessionStorage.getItem(KEY)
}

export function saveToken(token: string): void {
  sessionStorage.setItem(KEY, token)
}

export function clearToken(): void {
  sessionStorage.removeItem(KEY)
}
