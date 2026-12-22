import { useEffect, useRef, useState, type PointerEvent } from 'react'

interface Props {
  /** Se llama con la firma como PNG, o null si se borró. */
  onChange: (signature: Blob | null) => void
}

/** Recuadro para firmar con el dedo (o el mouse). */
export function SignaturePad({ onChange }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const drawing = useRef(false)
  const [empty, setEmpty] = useState(true)

  useEffect(() => {
    const c = canvas.current
    const context = c?.getContext('2d')
    if (!c || !context) return
    // Resolución real del recuadro para que el trazo no salga borroso.
    const ratio = window.devicePixelRatio || 1
    c.width = c.clientWidth * ratio
    c.height = c.clientHeight * ratio
    context.scale(ratio, ratio)
    context.lineWidth = 2.5
    context.lineCap = 'round'
    context.lineJoin = 'round'
    context.strokeStyle = '#1c1917'
  }, [])

  function point(event: PointerEvent<HTMLCanvasElement>): [number, number] {
    const rect = event.currentTarget.getBoundingClientRect()
    return [event.clientX - rect.left, event.clientY - rect.top]
  }

  function start(event: PointerEvent<HTMLCanvasElement>) {
    const context = canvas.current?.getContext('2d')
    if (!context) return
    event.currentTarget.setPointerCapture(event.pointerId)
    drawing.current = true
    const [x, y] = point(event)
    context.beginPath()
    context.moveTo(x, y)
  }

  function move(event: PointerEvent<HTMLCanvasElement>) {
    const context = canvas.current?.getContext('2d')
    if (!drawing.current || !context) return
    const [x, y] = point(event)
    context.lineTo(x, y)
    context.stroke()
    setEmpty(false)
  }

  function end() {
    if (!drawing.current) return
    drawing.current = false
    canvas.current?.toBlob((blob) => onChange(blob), 'image/png')
  }

  function clear() {
    const c = canvas.current
    c?.getContext('2d')?.clearRect(0, 0, c.width, c.height)
    setEmpty(true)
    onChange(null)
  }

  return (
    <div className="flex flex-col gap-1">
      <canvas
        ref={canvas}
        aria-label="Recuadro para firmar"
        onPointerDown={start}
        onPointerMove={move}
        onPointerUp={end}
        onPointerLeave={end}
        className="h-36 w-full touch-none rounded-lg border border-dashed border-stone-400 bg-white"
      />
      <div className="flex items-center justify-between text-xs text-stone-500">
        <span>{empty ? 'Que firme acá quien recibe' : 'Firma lista'}</span>
        {!empty && (
          <button type="button" onClick={clear} className="underline">
            Borrar firma
          </button>
        )}
      </div>
    </div>
  )
}
