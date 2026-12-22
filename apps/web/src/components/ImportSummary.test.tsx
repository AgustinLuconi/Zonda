import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { ImportResult } from '../lib/api'
import { ImportSummary } from './ImportSummary'

afterEach(cleanup)

const base: ImportResult = { dry_run: true, total_rows: 3, valid_rows: 3, created: 0, geocoded: 0, errors: [] }

function show(result: ImportResult, onConfirm = vi.fn()) {
  render(
    <ImportSummary result={result} fileName="envios.csv" importing={false} onConfirm={onConfirm} onCancel={vi.fn()} />,
  )
  return onConfirm
}

describe('ImportSummary', () => {
  it('ofrece cargar cuando no hay errores', () => {
    const onConfirm = show(base)
    fireEvent.click(screen.getByRole('button', { name: 'Cargar 3 envíos' }))
    expect(onConfirm).toHaveBeenCalledOnce()
  })

  it('muestra los errores por fila y no ofrece cargar', () => {
    show({ ...base, valid_rows: 2, errors: [{ row: 4, field: 'lat/lon', message: 'Falta la ubicación' }] })
    expect(screen.getByText('Falta la ubicación')).toBeTruthy()
    expect(screen.queryByRole('button', { name: /Cargar/ })).toBeNull()
  })

  it('confirma lo que se cargó', () => {
    show({ ...base, dry_run: false, created: 3 })
    expect(screen.getByRole('status').textContent).toBe('Se cargaron 3 envíos de envios.csv.')
  })
})

describe('ImportSummary con direcciones ubicadas', () => {
  it('avisa cuántas hay que revisar', () => {
    show({ ...base, geocoded: 2 })
    expect(screen.getByText(/2 se ubicaron a partir de la dirección/)).toBeTruthy()
  })
})
