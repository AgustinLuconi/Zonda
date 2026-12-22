import type { ImportResult } from '../lib/api'

const MAX_ERRORS_SHOWN = 50

interface Props {
  result: ImportResult
  fileName: string
  importing: boolean
  onConfirm: () => void
  onCancel: () => void
}

/** Resultado de validar un CSV: errores por fila, o el botón para confirmar la carga. */
export function ImportSummary({ result, fileName, importing, onConfirm, onCancel }: Props) {
  if (!result.dry_run) {
    return (
      <p role="status" className="rounded-lg border border-green-200 bg-green-50 p-3 text-sm text-green-800">
        Se cargaron {result.created} envíos de {fileName}.
      </p>
    )
  }

  if (result.errors.length > 0) {
    const shown = result.errors.slice(0, MAX_ERRORS_SHOWN)
    return (
      <section className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm">
        <p className="font-medium text-red-800">
          {fileName} tiene {result.errors.length} {result.errors.length === 1 ? 'problema' : 'problemas'}. No se
          cargó nada: corregilos y volvé a subir el archivo.
        </p>
        <table className="mt-3 w-full text-left text-red-900">
          <thead>
            <tr className="text-xs uppercase">
              <th className="py-1 pr-3">Fila</th>
              <th className="py-1 pr-3">Columna</th>
              <th className="py-1">Problema</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((e, i) => (
              <tr key={`${e.row}-${e.field}-${i}`} className="border-t border-red-200">
                <td className="py-1 pr-3">{e.row}</td>
                <td className="py-1 pr-3">{e.field ?? '—'}</td>
                <td className="py-1">{e.message}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {result.errors.length > MAX_ERRORS_SHOWN && (
          <p className="mt-2 text-red-800">Y {result.errors.length - MAX_ERRORS_SHOWN} más.</p>
        )}
        <button type="button" onClick={onCancel} className="mt-3 text-red-800 underline">
          Elegir otro archivo
        </button>
      </section>
    )
  }

  return (
    <section className="flex flex-wrap items-center gap-3 rounded-lg border border-zonda-100 bg-zonda-50 p-4 text-sm">
      <p className="text-stone-800">
        {fileName}: {result.valid_rows} envíos listos para cargar, sin errores.
        {result.geocoded > 0 &&
          ` ${result.geocoded} se ubicaron a partir de la dirección; revisalos en el mapa después de cargar.`}
      </p>
      <div className="ml-auto flex gap-2">
        <button type="button" onClick={onCancel} className="rounded-md border border-stone-300 px-3 py-1.5">
          Cancelar
        </button>
        <button
          type="button"
          onClick={onConfirm}
          disabled={importing}
          className="rounded-md bg-zonda-600 px-3 py-1.5 font-semibold text-white disabled:opacity-70"
        >
          {importing ? 'Cargando…' : `Cargar ${result.valid_rows} envíos`}
        </button>
      </div>
    </section>
  )
}
