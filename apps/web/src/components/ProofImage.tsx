import { useQuery } from '@tanstack/react-query'
import { useEffect, useMemo } from 'react'
import { fetchImage } from '../lib/api'

/** Muestra una foto o firma de entrega. Se baja con el token, por eso no alcanza con un <img src>. */
export function ProofImage({ path, alt }: { path: string; alt: string }) {
  const image = useQuery({ queryKey: ['proof', path], queryFn: () => fetchImage(path), staleTime: Infinity })
  const url = useMemo(() => (image.data ? URL.createObjectURL(image.data) : null), [image.data])
  useEffect(() => () => {
    if (url) URL.revokeObjectURL(url)
  }, [url])

  if (image.error) return <p className="text-xs text-red-700">No se pudo cargar: {image.error.message}</p>
  if (!url) return <p className="text-xs text-stone-500">Cargando…</p>
  return (
    <a href={url} target="_blank" rel="noreferrer">
      <img src={url} alt={alt} className="max-h-40 rounded border border-stone-200 bg-white object-contain" />
    </a>
  )
}
