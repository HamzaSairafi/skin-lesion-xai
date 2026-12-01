import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, expect, test, vi } from 'vitest'
import { Analysis } from '../src/Analysis.jsx'
import { backend, browserMocks, file, MODEL, png, response, result } from './analysisFixtures.js'

const imageId = result().imageId
const encoded = btoa(String.fromCharCode(...png()))
const map = target => ({ status: 'ok', target, width: 8, height: 6, pngBase64: encoded })
const reply = (target, explanation = map(target)) => response({ modelId: MODEL.modelId, imageId, explanation })
const button = target => screen.getByRole('button', { name: target, exact: true })

beforeEach(() => {
  browserMocks()
  let serial = 0
  URL.createObjectURL.mockImplementation(() => `blob:fixture-${++serial}`)
  vi.stubGlobal('createImageBitmap', vi.fn(async () => ({ width: 8, height: 6, close: vi.fn() })))
})

async function start() {
  const input = screen.getByLabelText('Dermoscopic image')
  await waitFor(() => expect(input.disabled).toBe(false))
  fireEvent.change(input, { target: { files: [file()] } })
  await screen.findByAltText('Selected image preview')
  fireEvent.click(button('Analyze'))
  return screen.findByRole('table', { name: 'Model scores' })
}

test('keeps initial predicted map, switches every target without reclassifying, and changes opacity locally', async () => {
  const requests = backend({
    analyze: () => response(result({ explanation: map('SK') })),
    explain: ({ body }) => reply(body.get('target')),
  })
  render(<Analysis />)
  const scores = (await start()).textContent
  await screen.findByAltText('Grad-CAM attribution map')
  expect(button('SK').getAttribute('aria-pressed')).toBe('true')
  expect(screen.getByText(/not diagnostic probabilities/i)).toBeTruthy()
  expect(screen.getByAltText('Original image')).toBeTruthy()
  const opacity = screen.getByRole('slider', { name: 'Overlay opacity' })
  const overlay = screen.getByAltText('Grad-CAM overlay')
  const before = requests.mock.calls.length
  const src = overlay.getAttribute('src')
  fireEvent.change(opacity, { target: { value: '27' } })
  expect(overlay.style.opacity).toBe('0.27')
  expect(overlay.getAttribute('src')).toBe(src)
  expect(requests).toHaveBeenCalledTimes(before)
  for (const target of ['MEL', 'NV', 'SK']) {
    fireEvent.click(button(target))
    await waitFor(() => expect(button(target).getAttribute('aria-pressed')).toBe('true'))
    await screen.findByAltText('Grad-CAM attribution map')
    expect(screen.getByRole('table', { name: 'Model scores' }).textContent).toBe(scores)
  }
  const posts = requests.mock.calls.filter(([, options]) => options?.method === 'POST')
  expect(posts.map(([path]) => path)).toEqual(['/api/analyze', '/api/explain', '/api/explain', '/api/explain'])
  for (const [, { body }] of posts.slice(1)) {
    expect(body.get('modelId')).toBe(MODEL.modelId)
    expect(body.get('imageId')).toBe(imageId)
    expect(body.get('image').name).toBe('image.png')
    expect(new Uint8Array(await body.get('image').arrayBuffer())).toEqual(png())
  }
  expect(URL.revokeObjectURL.mock.calls.length).toBeGreaterThanOrEqual(3)
})

test('locks image, submit and targets and clears prior map while switching', async () => {
  let resolve
  const explain = vi.fn(() => new Promise(done => { resolve = done }))
  backend({ analyze: () => response(result({ explanation: map('SK') })), explain })
  render(<Analysis />)
  await start()
  await screen.findByAltText('Grad-CAM attribution map')
  fireEvent.click(button('MEL'))
  fireEvent.click(button('NV'))
  expect(explain).toHaveBeenCalledTimes(1)
  expect(button('Analyze').disabled).toBe(true)
  expect(button('NV').disabled).toBe(true)
  expect(screen.getByLabelText('Dermoscopic image').disabled).toBe(true)
  expect(screen.queryByAltText('Grad-CAM attribution map')).toBeNull()
  resolve(reply('MEL', { status: 'empty', target: 'MEL' }))
  await screen.findByText(/No positive attribution/)
  expect(button('NV').disabled).toBe(false)
  expect(screen.queryByAltText('Grad-CAM overlay')).toBeNull()
})

test('keeps scores after initial and target-only failure and retries the explanation alone', async () => {
  const initial = { status: 'error', target: 'SK', error: { code: 'explanation_failed', message: 'Initial failure.' } }
  const explain = vi.fn().mockImplementationOnce(() => response({ error: { code: 'explanation_failed', message: 'Target failed.' } }, 500))
    .mockImplementation(() => reply('SK'))
  const fetch = backend({ analyze: () => response(result({ explanation: initial })), explain })
  render(<Analysis />)
  const scores = (await start()).textContent
  await screen.findByText('Initial failure.')
  fireEvent.click(button('Retry explanation'))
  await screen.findByText('Target failed.')
  expect(screen.getByRole('table').textContent).toBe(scores)
  fireEvent.click(button('Retry explanation'))
  await screen.findByAltText('Grad-CAM attribution map')
  expect(fetch.mock.calls.filter(([path, options]) => path === '/api/analyze' && options.method === 'POST')).toHaveLength(1)
})

test.each([
  ['HTTP 409', () => response({ error: { code: 'model_changed', message: 'Model changed.' } }, 409)],
  ['mismatched image', () => response({ modelId: MODEL.modelId, imageId: 'b'.repeat(64), explanation: map('MEL') })],
])('%s clears stale results, refreshes model state and requires Analyze again', async (_, explain) => {
  const fetch = backend({ explain })
  render(<Analysis />)
  await start()
  fireEvent.click(button('MEL'))
  expect((await screen.findByRole('alert')).textContent).toMatch(/analyze the image again/i)
  await waitFor(() => expect(button('Analyze').disabled).toBe(false))
  expect(screen.queryByRole('table')).toBeNull()
  expect(fetch.mock.calls.filter(([path]) => path === '/api/model')).toHaveLength(2)
  expect(screen.getByAltText('Selected image preview')).toBeTruthy()
})

test.each(['not base64!', btoa(String.fromCharCode(...png(6, 8)))])(
  'rejects a malformed attribution PNG without losing verified scores', async pngBase64 => {
    backend({ analyze: () => response(result({ explanation: { ...map('SK'), pngBase64 } })) })
    render(<Analysis />)
    await start()
    expect((await screen.findByRole('alert')).textContent).toMatch(/attribution image/i)
    expect(screen.queryByAltText('Grad-CAM attribution map')).toBeNull()
  },
)

test('closes a bitmap that resolves after unmount and never creates an overlay URL', async () => {
  let resolve
  createImageBitmap.mockImplementation(() => new Promise(done => { resolve = done }))
  backend({ analyze: () => response(result({ explanation: map('SK') })) })
  const view = render(<Analysis />)
  await start()
  await waitFor(() => expect(resolve).toBeTruthy())
  view.unmount()
  const close = vi.fn()
  resolve({ width: 8, height: 6, close })
  await waitFor(() => expect(close).toHaveBeenCalledOnce())
  expect(URL.createObjectURL).toHaveBeenCalledTimes(1)
  expect(URL.revokeObjectURL).toHaveBeenCalledTimes(1)
})
