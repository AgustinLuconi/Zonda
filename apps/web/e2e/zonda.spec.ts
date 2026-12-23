import { expect, test, type APIRequestContext, type Page } from '@playwright/test'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const here = path.dirname(fileURLToPath(import.meta.url))
const EMAIL = process.env.E2E_EMAIL ?? 'admin@zonda.test'
const PASSWORD = process.env.E2E_PASSWORD ?? ''
const SHOTS = path.join(here, '..', 'test-results', 'capturas')

test.describe.configure({ mode: 'serial' })

/** Ids distintos que el mapa dibujó en una capa (lo que se ve en pantalla, no lo que hay en la base). */
async function renderedIds(page: Page, map: string, layer: string, prop: string): Promise<string[]> {
  return page.evaluate(
    ({ map, layer, prop }) => {
      const instance = window.__zondaMaps?.[map]
      if (!instance || !instance.getLayer(layer)) return []
      const ids = instance.queryRenderedFeatures({ layers: [layer] }).map((f) => String(f.properties?.[prop]))
      return [...new Set(ids)].sort()
    },
    { map, layer, prop },
  )
}

async function mapState(page: Page, map: string) {
  return page.evaluate((name) => {
    const instance = window.__zondaMaps?.[name]
    const canvas = document.createElement('canvas')
    return {
      exposed: Boolean(instance),
      styleLoaded: instance?.isStyleLoaded() ?? false,
      loaded: instance?.loaded() ?? false,
      moving: instance?.isMoving() ?? false,
      webgl2: Boolean(canvas.getContext('webgl2')),
    }
  }, map)
}

/** Espera a que el mapa termine de cargar el estilo y las teselas y quede quieto. */
async function waitForMapIdle(page: Page, map: string) {
  try {
    await page.waitForFunction(
      (name) => {
        const instance = window.__zondaMaps?.[name]
        return Boolean(instance?.isStyleLoaded() && instance.loaded() && !instance.isMoving())
      },
      map,
      { timeout: 45_000 },
    )
  } catch (error) {
    console.log(`Estado del mapa "${map}":`, JSON.stringify(await mapState(page, map)))
    throw error
  }
}

async function apiToken(request: APIRequestContext): Promise<string> {
  const response = await request.post('/api/auth/login', { form: { username: EMAIL, password: PASSWORD } })
  expect(response.ok()).toBeTruthy()
  return ((await response.json()) as { access_token: string }).access_token
}

async function shipmentsByReference(request: APIRequestContext) {
  const token = await apiToken(request)
  const response = await request.get('/api/shipments?limit=500', { headers: { Authorization: `Bearer ${token}` } })
  expect(response.ok()).toBeTruthy()
  const list = (await response.json()) as {
    reference: string
    status: string
    location: { lat: number; lon: number }
    location_source: string
  }[]
  return new Map(list.map((s) => [s.reference, s]))
}

test.beforeEach(async ({ page }) => {
  expect(PASSWORD, 'falta E2E_PASSWORD').not.toBe('')
  // Lo que el navegador avisa queda en el registro de la corrida, para entender una falla.
  page.on('console', (m) => {
    if (m.type() === 'error' || m.type() === 'warning') console.log(`[navegador ${m.type()}] ${m.text()}`)
  })
  page.on('pageerror', (e) => console.log(`[navegador excepción] ${e.message}`))
  page.on('requestfailed', (r) => console.log(`[navegador pedido fallido] ${r.url()} ${r.failure()?.errorText}`))
  await page.goto('/')
  await page.getByLabel('Email').fill(EMAIL)
  await page.getByLabel('Contraseña').fill(PASSWORD)
  await page.getByRole('button', { name: 'Ingresar' }).click()
  await expect(page.getByRole('button', { name: 'Salir' })).toBeVisible()
})

test('carga un CSV, muestra los puntos en el mapa y guarda un punto arrastrado', async ({ page, request }) => {
  await page.locator('input[type=file]').setInputFiles(path.join(here, 'envios.csv'))
  await page.getByRole('button', { name: 'Cargar 5 envíos' }).click()
  await expect(page.getByRole('row')).toHaveCount(6) // encabezado + 5 envíos

  // El mapa base carga (estilo y teselas de OpenFreeMap) y dibuja los 5 puntos.
  await waitForMapIdle(page, 'shipments')
  await expect.poll(() => renderedIds(page, 'shipments', 'shipments', 'reference')).toEqual([
    'E2E-01',
    'E2E-02',
    'E2E-03',
    'E2E-04',
    'E2E-05',
  ])
  await page.screenshot({ path: path.join(SHOTS, '1-envios-en-el-mapa.png') })

  // Elegir un envío muestra su marcador arrastrable; arrastrarlo guarda la ubicación nueva.
  const before = (await shipmentsByReference(request)).get('E2E-03')
  expect(before?.location_source).toBe('file')
  await page.getByRole('row', { name: /E2E-03/ }).click()
  const marker = page.locator('.maplibregl-marker')
  await expect(marker).toHaveCount(1)
  await waitForMapIdle(page, 'shipments')

  const box = await marker.boundingBox()
  expect(box).not.toBeNull()
  const x = box!.x + box!.width / 2
  const y = box!.y + box!.height - 4
  const saved = page.waitForResponse((r) => r.url().includes('/location') && r.request().method() === 'PUT')
  await page.mouse.move(x, y)
  await page.mouse.down()
  await page.mouse.move(x + 60, y + 40, { steps: 12 })
  await page.mouse.up()
  expect((await saved).ok()).toBeTruthy()

  const after = (await shipmentsByReference(request)).get('E2E-03')
  expect(after?.location_source).toBe('manual')
  expect(after?.location).not.toEqual(before?.location)
  await page.screenshot({ path: path.join(SHOTS, '2-punto-arrastrado.png') })
})

test('carga la flota, arma un plan, lo dibuja en el mapa y lo confirma', async ({ page, request }) => {
  await page.getByRole('button', { name: 'Flota' }).click()

  const depot = page.getByRole('form', { name: 'Nuevo depósito' })
  await depot.getByLabel('Nombre').fill('Depósito Centro')
  await depot.getByLabel('Latitud (opcional)').fill('-32,8895')
  await depot.getByLabel('Longitud (opcional)').fill('-68,8458')
  await depot.getByRole('button', { name: 'Guardar depósito' }).click()
  await expect(page.getByRole('region', { name: 'Depósitos' }).getByText('Depósito Centro')).toBeVisible()

  const vehicle = page.getByRole('form', { name: 'Nuevo vehículo' })
  await vehicle.getByLabel('Nombre').fill('Camioneta 1')
  await vehicle.getByLabel('Capacidad (kg)').fill('100')
  await vehicle.getByRole('button', { name: 'Guardar vehículo' }).click()
  await expect(page.getByRole('region', { name: 'Vehículos' }).getByText('Camioneta 1')).toBeVisible()

  await page.getByRole('button', { name: 'Planes' }).click()
  // El plan se calcula en segundo plano y aparece cuando el proceso termina.
  await page.getByRole('button', { name: 'Armar plan' }).click()
  await expect(page.getByText('El plan está listo.')).toBeVisible()

  const detail = page.getByRole('region', { name: 'Detalle del plan' })
  await expect(detail.getByText('Borrador')).toBeVisible()
  await expect(detail.getByRole('heading', { name: 'Camioneta 1' })).toBeVisible()
  await expect(detail.getByText(/5 paradas/)).toBeVisible()

  // El mapa dibuja la ruta y las 5 paradas numeradas.
  await waitForMapIdle(page, 'routes')
  await expect.poll(() => renderedIds(page, 'routes', 'routes', 'vehicle_id').then((ids) => ids.length)).toBe(1)
  await expect.poll(() => renderedIds(page, 'routes', 'stops', 'shipment_id').then((ids) => ids.length)).toBe(5)
  await page.screenshot({ path: path.join(SHOTS, '3-plan-en-el-mapa.png') })

  await detail.getByRole('button', { name: 'Optimizar de nuevo' }).click()
  await expect(page.getByText('El plan se volvió a optimizar.')).toBeVisible()
  await expect(detail.getByText(/5 paradas/)).toBeVisible()

  // Ajuste manual: sacar una parada de la ruta, volver a asignarla (queda última) y subirla.
  const routeCard = detail
    .getByRole('listitem')
    .filter({ has: page.getByRole('heading', { name: 'Camioneta 1' }) })
  await detail.getByLabel('Mover E2E-01').selectOption({ label: 'Sin asignar' })
  await expect(detail.getByRole('region', { name: 'Sin asignar' })).toContainText('E2E-01')
  await expect(detail.getByText(/4 paradas/)).toBeVisible()

  await detail.getByLabel('Asignar E2E-01').selectOption({ label: 'Camioneta 1' })
  await expect(detail.getByText(/5 paradas/)).toBeVisible()
  await expect(detail.getByRole('region', { name: 'Sin asignar' })).toHaveCount(0)
  const stopsText = () => routeCard.locator('ol > li').allInnerTexts()
  await expect.poll(async () => (await stopsText()).at(-1)).toContain('E2E-01')

  await detail.getByRole('button', { name: 'Subir E2E-01' }).click()
  await expect.poll(async () => (await stopsText()).at(-2)).toContain('E2E-01')
  await waitForMapIdle(page, 'routes')
  await expect.poll(() => renderedIds(page, 'routes', 'stops', 'shipment_id').then((ids) => ids.length)).toBe(5)
  await page.screenshot({ path: path.join(SHOTS, '3b-plan-ajustado.png') })

  await detail.getByRole('button', { name: 'Confirmar plan' }).click()
  await expect(detail.getByText('Confirmado')).toBeVisible()
  const shipments = await shipmentsByReference(request)
  expect([...shipments.values()].map((s) => s.status)).toEqual(Array(5).fill('planned'))

  // Al volver a entrar, el plan sigue guardado.
  await page.reload()
  await page.getByRole('button', { name: 'Planes' }).click()
  await expect(page.getByRole('region', { name: 'Planes guardados' }).getByText('Confirmado')).toBeVisible()
  await page.screenshot({ path: path.join(SHOTS, '4-plan-confirmado.png') })
})

test('el chofer ve su ruta del día y marca las entregas', async ({ page }) => {
  const driverEmail = 'chofer.e2e@zonda.test'
  const driverPassword = `${PASSWORD}-chofer`

  await page.getByRole('button', { name: 'Usuarios' }).click()
  const form = page.getByRole('form', { name: 'Nuevo usuario' })
  await form.getByLabel('Nombre y apellido').fill('Chofer de Prueba')
  await form.getByLabel('Email').fill(driverEmail)
  await form.getByLabel('Rol').selectOption({ label: 'Chofer' })
  await form.getByLabel(/Contraseña inicial/).fill(driverPassword)
  await form.getByRole('button', { name: 'Crear usuario' }).click()
  await expect(page.getByRole('region', { name: 'Usuarios' }).getByText('Chofer de Prueba')).toBeVisible()

  await page.getByRole('button', { name: 'Flota' }).click()
  await page.getByLabel('Chofer de Camioneta 1').selectOption({ label: 'Chofer de Prueba' })
  await expect(page.getByLabel('Chofer de Camioneta 1')).toHaveValue(/.+/)

  await page.getByRole('button', { name: 'Salir' }).click()
  await page.getByLabel('Email').fill(driverEmail)
  await page.getByLabel('Contraseña').fill(driverPassword)
  await page.getByRole('button', { name: 'Ingresar' }).click()

  const route = page.getByRole('region', { name: 'Tu ruta' })
  await expect(route.getByText('Tu ruta de hoy')).toBeVisible()
  await expect(route.getByText('0 de 5 paradas hechas')).toBeVisible()
  await waitForMapIdle(page, 'routes')
  await expect.poll(() => renderedIds(page, 'routes', 'stops', 'shipment_id').then((ids) => ids.length)).toBe(5)

  const first = route.getByRole('listitem', { name: /^Parada 1:/ })
  await expect(first.getByRole('link', { name: 'Cómo llegar' })).toHaveAttribute('href', /google\.com\/maps\/dir/)

  // Entrega con prueba: quién recibió, una foto y la firma dibujada en el recuadro.
  await first.getByRole('button', { name: 'Entregado' }).click()
  await first.getByLabel('Quién recibió (opcional)').fill('Portero Juan')
  await first.getByLabel('Foto (opcional)').setInputFiles(path.join(here, 'foto-entrega.png'))
  const pad = await first.getByLabel('Recuadro para firmar').boundingBox()
  expect(pad).not.toBeNull()
  await page.mouse.move(pad!.x + 20, pad!.y + 30)
  await page.mouse.down()
  await page.mouse.move(pad!.x + 120, pad!.y + 90, { steps: 10 })
  await page.mouse.move(pad!.x + 200, pad!.y + 40, { steps: 10 })
  await page.mouse.up()
  await expect(first.getByText('Firma lista')).toBeVisible()
  await first.getByRole('button', { name: 'Confirmar entrega' }).click()
  await expect(first.getByText('Entregado', { exact: true })).toBeVisible()
  await expect(first.getByText('Recibió: Portero Juan')).toBeVisible()
  for (const kind of ['Foto', 'Firma']) {
    const image = first.getByRole('img', { name: new RegExp(`^${kind} de`) })
    await expect(image).toBeVisible()
    await expect.poll(() => image.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(0)
  }

  const second = route.getByRole('listitem', { name: /^Parada 2:/ })
  await second.getByRole('button', { name: 'No se pudo entregar' }).click()
  await second.getByRole('textbox').fill('No había nadie')
  await second.getByRole('button', { name: 'Guardar' }).click()
  await expect(second.getByText('Motivo: No había nadie')).toBeVisible()
  await expect(route.getByText('2 de 5 paradas hechas')).toBeVisible()
  await page.screenshot({ path: path.join(SHOTS, '5-vista-del-chofer.png') })

  // Al volver a entrar, lo marcado sigue guardado.
  await page.reload()
  await expect(route.getByText('2 de 5 paradas hechas')).toBeVisible()

  // El despacho ve la prueba de entrega en el plan.
  await page.getByRole('button', { name: 'Salir' }).click()
  await page.getByLabel('Email').fill(EMAIL)
  await page.getByLabel('Contraseña').fill(PASSWORD)
  await page.getByRole('button', { name: 'Ingresar' }).click()
  await page.getByRole('button', { name: 'Planes' }).click()
  await page.getByRole('region', { name: 'Planes guardados' }).getByRole('button').first().click()
  const detail = page.getByRole('region', { name: 'Detalle del plan' })
  await expect(detail.getByText('Entregado · recibió Portero Juan')).toBeVisible()
  await detail.getByText('Ver prueba de entrega').click()
  const signature = detail.getByRole('img', { name: /^Firma de/ })
  await expect(signature).toBeVisible()
  await expect.poll(() => signature.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(0)
  await page.screenshot({ path: path.join(SHOTS, '6-prueba-de-entrega-en-el-plan.png') })
})
