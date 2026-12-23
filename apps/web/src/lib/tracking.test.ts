import { describe, expect, it } from 'vitest'
import { isStale, positionAge } from './tracking'

const now = new Date('2026-12-23T12:00:00Z')

describe('positionAge', () => {
  it('dice cuánto hace en palabras', () => {
    expect(positionAge('2026-12-23T11:59:30Z', now)).toBe('hace menos de un minuto')
    expect(positionAge('2026-12-23T11:59:00Z', now)).toBe('hace 1 minuto')
    expect(positionAge('2026-12-23T11:35:00Z', now)).toBe('hace 25 minutos')
    expect(positionAge('2026-12-23T09:00:00Z', now)).toBe('hace 3 horas')
  })

  it('una hora futura cuenta como recién', () => {
    expect(positionAge('2026-12-23T12:05:00Z', now)).toBe('hace menos de un minuto')
  })
})

describe('isStale', () => {
  it('apaga las posiciones de hace más de 10 minutos', () => {
    expect(isStale('2026-12-23T11:55:00Z', now)).toBe(false)
    expect(isStale('2026-12-23T11:45:00Z', now)).toBe(true)
  })
})
