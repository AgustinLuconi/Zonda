import { describe, expect, it } from 'vitest'
import { parseCoordinate } from './coords'

describe('parseCoordinate', () => {
  it('acepta coma o punto', () => {
    expect(parseCoordinate('-32,8895')).toBe(-32.8895)
    expect(parseCoordinate(' -68.8458 ')).toBe(-68.8458)
  })
  it('devuelve null si está vacío o no es un número', () => {
    expect(parseCoordinate('')).toBeNull()
    expect(parseCoordinate('abc')).toBeNull()
  })
})
