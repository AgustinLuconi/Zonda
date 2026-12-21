import { describe, expect, it } from 'vitest'
import { formatDuration, formatKm, routeColor } from './format'

describe('format', () => {
  it('formatea kilómetros', () => {
    expect(formatKm(12345)).toBe('12,3 km')
  })

  it('formatea duraciones', () => {
    expect(formatDuration(300)).toBe('5 min')
    expect(formatDuration(3600)).toBe('1 h')
    expect(formatDuration(5400)).toBe('1 h 30 min')
  })

  it('repite los colores cuando hay muchas rutas', () => {
    expect(routeColor(0)).toBe(routeColor(7))
  })
})
