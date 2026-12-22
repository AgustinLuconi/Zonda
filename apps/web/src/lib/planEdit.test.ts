import { describe, expect, it } from 'vitest'
import { moveStop, shiftStop } from './planEdit'

const routes = [
  { vehicle_id: 'v1', shipment_ids: ['a', 'b', 'c'] },
  { vehicle_id: 'v2', shipment_ids: ['d'] },
]

describe('ajuste manual', () => {
  it('pasa una parada al final de otra ruta', () => {
    expect(moveStop(routes, 'b', 'v2')).toEqual([
      { vehicle_id: 'v1', shipment_ids: ['a', 'c'] },
      { vehicle_id: 'v2', shipment_ids: ['d', 'b'] },
    ])
  })

  it('crea la ruta de un vehículo que no tenía', () => {
    expect(moveStop(routes, 'a', 'v3')).toContainEqual({ vehicle_id: 'v3', shipment_ids: ['a'] })
  })

  it('deja una parada sin asignar y borra la ruta vacía', () => {
    expect(moveStop(routes, 'd', null)).toEqual([{ vehicle_id: 'v1', shipment_ids: ['a', 'b', 'c'] }])
  })

  it('asigna un envío que no estaba en ninguna ruta', () => {
    expect(moveStop(routes, 'x', 'v1')[0].shipment_ids).toEqual(['a', 'b', 'c', 'x'])
  })

  it('reordena dentro de la ruta y no se sale de los bordes', () => {
    expect(shiftStop(routes, 'b', -1)[0].shipment_ids).toEqual(['b', 'a', 'c'])
    expect(shiftStop(routes, 'c', 1)[0].shipment_ids).toEqual(['a', 'b', 'c'])
  })

  it('no modifica la lista original', () => {
    moveStop(routes, 'a', 'v2')
    shiftStop(routes, 'b', 1)
    expect(routes[0].shipment_ids).toEqual(['a', 'b', 'c'])
  })
})
