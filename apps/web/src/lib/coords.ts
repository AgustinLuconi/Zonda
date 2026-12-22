/** Lee un número escrito a mano, con coma o punto decimal. Vacío o inválido: null. */
export function parseCoordinate(value: string): number | null {
  const text = value.trim().replace(',', '.')
  if (text === '') return null
  const number = Number(text)
  return Number.isFinite(number) ? number : null
}
