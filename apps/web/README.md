# Zonda Web

Panel de Zonda en React 19 + TypeScript + Vite, con Tailwind CSS, TanStack Query y MapLibre GL.
El mapa base es de [OpenFreeMap](https://openfreemap.org) (libre y sin clave).

```bash
npm install
npm run dev        # http://localhost:5173, con proxy de /api hacia la API en :8000
npm test           # tests con Vitest
npm run lint       # oxlint
npm run build
```

Por ahora la pantalla planifica una demo de 24 envíos y 3 vehículos en el Gran Mendoza usando
`POST /api/plans/preview`. Las rutas se dibujan en línea recta entre paradas; el próximo paso es
pedir la geometría por calles a OSRM.
