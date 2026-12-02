import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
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
  ['mismatched model', () => response({ modelId: 'b'.repeat(64), imageId, explanation: map('MEL') })],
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

function useNarrowViewport() {
  const media = Object.assign(new EventTarget(), { matches: false })
  vi.stubGlobal('matchMedia', vi.fn(() => media))
  return wide => act(() => {
    media.matches = wide
    media.dispatchEvent(new Event('change'))
  })
}

const presentation = name => within(screen.getByRole('group', { name: 'Comparison view' }))
  .getByRole('radio', { name, exact: true })
const shown = name => !screen.getByAltText(name).closest('figure').hidden

test('keeps narrow views, opacity, and scientific resources independent of the requested target', async () => {
  const resize = useNarrowViewport()
  const requests = backend({
    analyze: () => response(result({ explanation: map('SK') })),
    explain: ({ body }) => reply(body.get('target')),
  })
  render(<Analysis />)
  const scores = (await start()).textContent
  await waitFor(() => expect(button('MEL').disabled).toBe(false))
  expect(presentation('Original').checked).toBe(true)
  expect(shown('Original image')).toBe(true)
  expect(shown('Grad-CAM attribution map')).toBe(false)
  expect(shown('Grad-CAM overlay')).toBe(false)
  expect(button('SK').getAttribute('aria-pressed')).toBe('true')
  const mapUrl = screen.getByAltText('Grad-CAM attribution map').src
  const blob = URL.createObjectURL.mock.calls.at(-1)[0]
  const before = requests.mock.calls.length

  fireEvent.click(presentation('Grad-CAM'))
  expect(shown('Grad-CAM attribution map')).toBe(true)
  fireEvent.click(presentation('Overlay'))
  const slider = screen.getByRole('slider', { name: 'Overlay opacity' })
  expect(slider.value).toBe('55')
  fireEvent.change(slider, { target: { value: '31' } })
  expect(screen.getByText('31%')).toBeTruthy()
  expect(screen.getByAltText('Grad-CAM overlay').style.opacity).toBe('0.31')
  fireEvent.click(presentation('Original'))
  expect(screen.queryByRole('slider')).toBeNull()
  fireEvent.click(presentation('Overlay'))
  expect(screen.getByRole('slider').value).toBe('31')
  expect(screen.getByAltText('Grad-CAM overlay').src).toBe(mapUrl)
  expect(new Uint8Array(await blob.arrayBuffer())).toEqual(png())
  expect(requests).toHaveBeenCalledTimes(before)
  expect(createImageBitmap).toHaveBeenCalledOnce()
  expect(URL.createObjectURL).toHaveBeenCalledTimes(2)
  expect(URL.revokeObjectURL).not.toHaveBeenCalled()
  expect(screen.getByRole('table').textContent).toBe(scores)
  expect(button('SK').getAttribute('aria-pressed')).toBe('true')

  for (const target of ['NV', 'MEL', 'SK']) {
    fireEvent.click(button(target))
    await waitFor(() => expect(screen.getByRole('slider').value).toBe('31'))
    expect(presentation('Overlay').checked).toBe(true)
    expect(button(target).getAttribute('aria-pressed')).toBe('true')
    expect(screen.getByRole('table').textContent).toBe(scores)
  }
  resize(true)
  expect(screen.queryByRole('group', { name: 'Comparison view' })).toBeNull()
  expect(['Original image', 'Grad-CAM attribution map', 'Grad-CAM overlay'].every(shown)).toBe(true)
  resize(false)
  expect(presentation('Overlay').checked).toBe(true)
  expect(screen.getByRole('slider').value).toBe('31')
  fireEvent.click(button('Analyze'))
  await waitFor(() => expect(button('MEL').disabled).toBe(false))
  expect(presentation('Original').checked).toBe(true)
  fireEvent.click(presentation('Overlay'))
  expect(screen.getByRole('slider').value).toBe('55')
})

test.each([
  ['controller abortion', true],
  ['generation invalidation with an ineffective controller', false],
])('rejects a late Explain reply after a fresh mount by %s', async (_, aborts) => {
  let finish, signal
  backend({
    analyze: () => response(result({ explanation: map('SK') })),
    explain: options => {
      signal = options.signal
      return new Promise(resolve => { finish = resolve })
    },
  })
  const previous = render(<Analysis />)
  await start()
  await waitFor(() => expect(button('NV').disabled).toBe(false))
  fireEvent.click(button('NV'))
  const controller = aborts ? null : vi.spyOn(AbortController.prototype, 'abort').mockImplementation(() => {})
  try {
    previous.unmount()
    expect(signal.aborted).toBe(aborts)
  } finally {
    controller?.mockRestore()
  }
  render(<Analysis />)
  await start()
  await waitFor(() => expect(button('NV').disabled).toBe(false))
  const current = screen.getByAltText('Grad-CAM attribution map').src
  await act(async () => finish(reply('NV')))
  expect(screen.getByAltText('Grad-CAM attribution map').src).toBe(current)
  expect(button('SK').getAttribute('aria-pressed')).toBe('true')
  expect(createImageBitmap).toHaveBeenCalledTimes(2)
  expect(URL.createObjectURL).toHaveBeenCalledTimes(4)
})

test('closes an outstanding Explain bitmap after unmount without attaching it to a fresh page', async () => {
  let finish, signal
  const close = vi.fn()
  createImageBitmap.mockImplementationOnce(() => new Promise(resolve => { finish = resolve }))
  backend({ explain: options => { signal = options.signal; return reply('NV') } })
  const previous = render(<Analysis />)
  await start()
  await waitFor(() => expect(button('NV').disabled).toBe(false))
  fireEvent.click(button('NV'))
  await waitFor(() => expect(finish).toBeTypeOf('function'))
  previous.unmount()
  render(<Analysis />)
  await start()
  await act(async () => finish({ width: 8, height: 6, close }))
  expect(signal.aborted).toBe(true)
  expect(close).toHaveBeenCalledOnce()
  expect(URL.createObjectURL).toHaveBeenCalledTimes(2)
  expect(URL.revokeObjectURL).toHaveBeenCalledTimes(1)
  expect(screen.queryByAltText('Grad-CAM attribution map')).toBeNull()
  expect(button('SK').getAttribute('aria-pressed')).toBe('true')
})

test('rejects an obsolete target and gives the selected view a map only after retry', async () => {
  useNarrowViewport()
  const explain = vi.fn().mockImplementationOnce(() => reply('SK')).mockImplementation(() => reply('NV'))
  backend({ explain })
  render(<Analysis />)
  const scores = (await start()).textContent
  fireEvent.click(presentation('Grad-CAM'))
  fireEvent.click(button('NV'))
  expect((await screen.findByRole('alert')).textContent).toMatch(/target did not match/)
  expect(presentation('Grad-CAM').checked).toBe(true)
  expect(screen.queryByAltText('Grad-CAM attribution map')).toBeNull()
  expect(screen.queryByRole('slider')).toBeNull()
  expect(screen.getByRole('table').textContent).toBe(scores)
  fireEvent.click(button('Retry explanation'))
  await screen.findByAltText('Grad-CAM attribution map')
  expect(explain.mock.calls.map(([options]) => options.body.get('target'))).toEqual(['NV', 'NV'])
  expect(shown('Grad-CAM attribution map')).toBe(true)
})
