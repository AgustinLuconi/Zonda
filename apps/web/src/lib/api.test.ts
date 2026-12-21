import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  ApiError,
  fetchMe,
  importShipments,
  login,
  setAccessToken,
  setUnauthorizedHandler,
  updateShipmentLocation,
} from './api'

function mockFetch(status: number, body: unknown) {
  const fn = vi.fn().mockResolvedValue(
    new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } }),
  )
  vi.stubGlobal('fetch', fn)
  return fn
}

afterEach(() => {
  vi.unstubAllGlobals()
  setAccessToken(null)
  setUnauthorizedHandler(null)
})

describe('api', () => {
  it('manda el login como formulario OAuth2', async () => {
    const fetch = mockFetch(200, { access_token: 't', token_type: 'bearer', expires_in: 60, user: {} })
    await login('a@b.com', 'clave-larga-1')
    const [url, init] = fetch.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('/api/auth/login')
    expect(String(init.body)).toBe('username=a%40b.com&password=clave-larga-1')
  })

  it('agrega el token en los pedidos', async () => {
    const fetch = mockFetch(200, { id: '1' })
    setAccessToken('abc')
    await fetchMe()
    const init = fetch.mock.calls[0][1] as RequestInit
    expect(new Headers(init.headers).get('Authorization')).toBe('Bearer abc')
  })

  it('avisa cuando la sesión vence', async () => {
    mockFetch(401, { detail: 'Sesión inválida o vencida' })
    const handler = vi.fn()
    setAccessToken('vencido')
    setUnauthorizedHandler(handler)
    await expect(fetchMe()).rejects.toBeInstanceOf(ApiError)
    expect(handler).toHaveBeenCalledOnce()
  })
})

describe('importShipments', () => {
  it('manda el archivo y el modo de prueba', async () => {
    const fetch = mockFetch(200, { dry_run: true, total_rows: 0, valid_rows: 0, created: 0, geocoded: 0, errors: [] })
    const file = new File(['a;b'], 'envios.csv', { type: 'text/csv' })
    await importShipments(file, true)
    const [url, init] = fetch.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('/api/shipments/import?dry_run=true')
    expect((init.body as FormData).get('file')).toBeInstanceOf(File)
  })
})

describe('updateShipmentLocation', () => {
  it('manda la nueva ubicación con PUT', async () => {
    const fetch = mockFetch(200, {})
    await updateShipmentLocation('abc', { lat: -32.9, lon: -68.8 })
    const [url, init] = fetch.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('/api/shipments/abc/location')
    expect(init.method).toBe('PUT')
    expect(JSON.parse(String(init.body))).toEqual({ location: { lat: -32.9, lon: -68.8 } })
  })
})
