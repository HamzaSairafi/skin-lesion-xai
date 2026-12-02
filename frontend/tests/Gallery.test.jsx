import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, expect, test, vi } from 'vitest'
import { Analysis } from '../src/Analysis.jsx'
import { backend, browserMocks, file, MODEL, png, response, result } from './analysisFixtures.js'

beforeEach(browserMocks)

const examples = ['MEL', 'MEL', 'SK', 'SK', 'NV', 'NV'].map((label, index) => ({
  id: `example-${index}`, label, fold: 3, source: 'ISIC Challenge 2017', sourceId: `ISIC_000000${index}`,
  permission: 'CC0 1.0', relationship: 'held_out_test', imageUrl: `/api/gallery/example-${index}/image`,
}))

function withGallery({ list = () => response({ examples }), asset = () => ({
  ok: true, blob: async () => new Blob([png()], { type: 'image/png' }),
}), ...options } = {}) {
  const base = backend(options)
  const fetch = vi.fn((path, args) => {
    if (path === '/api/gallery') return Promise.resolve(list(args))
    if (path.startsWith('/api/gallery/')) return Promise.resolve(asset(args))
    return base(path, args)
  })
  vi.stubGlobal('fetch', fetch)
  return fetch
}

const choose = () => screen.findByRole('button', { name: 'Select ISIC_0000000' })
const selected = () => screen.findByRole('img', { name: 'Selected image preview' })
const analyze = () => screen.getByRole('button', { name: 'Analyze' })

test('shows six examples and provenance and submits original bytes only after Analyze', async () => {
  const fetch = withGallery()
  const view = render(<Analysis />)
  const sample = await choose()
  expect(screen.getAllByRole('button', { name: /^Select ISIC/ })).toHaveLength(6)
  expect(screen.getAllByText(/CC0 1.0/)).toHaveLength(6)
  expect(screen.getAllByText(/Held-out test fold/)).toHaveLength(6)
  expect(screen.getAllByText(/ISIC Challenge 2017/)).toHaveLength(6)
  fireEvent.click(sample)
  await selected()
  expect(screen.getByText(/Selected dataset label.*Melanoma/)).toBeTruthy()
  expect(fetch.mock.calls.filter(([path]) => path === '/api/analyze')).toHaveLength(0)
  fireEvent.click(analyze())
  expect((await screen.findByText(/Predicted class/)).textContent).toContain('Seborrheic keratosis (SK)')
  const uploaded = fetch.mock.calls.find(([path]) => path === '/api/analyze')[1].body.get('image')
  expect(new Uint8Array(await uploaded.arrayBuffer())).toEqual(png())
  fireEvent.change(screen.getByLabelText('Dermoscopic image'), { target: { files: [file()] } })
  await selected()
  expect(screen.queryByText(/Selected dataset label/)).toBeNull()
  expect(screen.queryByText(/Predicted class/)).toBeNull()
  fireEvent.click(sample)
  await selected()
  view.unmount()
  expect(URL.revokeObjectURL).toHaveBeenCalledTimes(3)
})

test('contains gallery failures locally and retries both list and image', async () => {
  const failure = () => response({ error: { code: 'gallery_unavailable', message: 'Gallery unavailable.' } }, 503)
  withGallery({ list: vi.fn().mockImplementationOnce(failure).mockImplementation(() => response({ examples })),
    asset: vi.fn().mockImplementationOnce(failure).mockImplementation(() => ({
      ok: true, blob: async () => new Blob([png()], { type: 'image/png' }),
    })) })
  render(<Analysis />)
  await screen.findByText('Gallery unavailable.')
  expect(screen.getByLabelText('Dermoscopic image').disabled).toBe(false)
  fireEvent.click(screen.getByRole('button', { name: 'Retry gallery' }))
  fireEvent.click(await choose())
  fireEvent.click(await screen.findByRole('button', { name: 'Retry sample' }))
  await selected()
})

test('does not queue gallery choices and aborts an outstanding gallery fetch at unmount', async () => {
  let finish
  const asset = vi.fn(({ signal }) => new Promise(resolve => { finish = { resolve, signal } }))
  withGallery({ asset })
  const view = render(<Analysis />)
  const button = await choose()
  fireEvent.click(button)
  fireEvent.click(button)
  expect(asset).toHaveBeenCalledTimes(1)
  expect(screen.getByLabelText('Dermoscopic image').disabled).toBe(true)
  view.unmount()
  expect(finish.signal.aborted).toBe(true)
  await act(async () => finish.resolve({ ok: true, blob: async () => new Blob([png()]) }))
  expect(URL.createObjectURL).not.toHaveBeenCalled()
})

test('ignores stale manifest replies and keeps invalid manifests local', async () => {
  let finish
  withGallery({ list: vi.fn().mockImplementationOnce(({ signal }) =>
    new Promise(resolve => { finish = { resolve, signal } }))
    .mockImplementation(() => response({ examples: examples.slice(1) })) })
  render(<Analysis />)
  const refresh = await screen.findByRole('button', { name: 'Check backend' })
  await waitFor(() => expect(refresh.disabled).toBe(false))
  fireEvent.click(refresh)
  await screen.findByText('The backend returned invalid gallery data.')
  expect(finish.signal.aborted).toBe(true)
  await act(async () => finish.resolve(response({ examples })))
  expect(screen.queryByRole('button', { name: /^Select ISIC/ })).toBeNull()
  expect(screen.getByLabelText('Dermoscopic image').disabled).toBe(false)
})

test.each([
  ['missing permission', { permission: '' }],
  ['unrecognized relationship', { relationship: 'inferred-correct' }],
  ['invalid outer fold', { fold: 5 }],
  ['unregistered image route', { imageUrl: '/api/gallery/other/image' }],
])('rejects gallery metadata with %s without disabling uploads', async (_, invalid) => {
  const manifest = [{ ...examples[0], ...invalid }, ...examples.slice(1)]
  const requests = withGallery({ list: () => response({ examples: manifest }) })
  render(<Analysis />)
  await screen.findByText('The backend returned invalid gallery data.')
  expect(screen.queryByRole('button', { name: /^Select ISIC/ })).toBeNull()
  const input = screen.getByLabelText('Dermoscopic image')
  await waitFor(() => expect(input.disabled).toBe(false))
  fireEvent.change(input, { target: { files: [file()] } })
  await selected()
  expect(requests.mock.calls.filter(([path]) => path === '/api/analyze')).toHaveLength(0)
})

test('locks samples during analysis and explanation and refreshes relationships after replacement', async () => {
  let completeAnalysis, completeExplanation, current = MODEL
  const fetch = withGallery({
    list: () => response({ examples: examples.map(row => ({
      ...row, relationship: current === MODEL ? 'held_out_test' : 'validation',
    })) }),
    analyze: () => new Promise(resolve => { completeAnalysis = resolve }),
    explain: () => new Promise(resolve => { completeExplanation = resolve }),
  })
  vi.stubGlobal('fetch', (path, args) => path === '/api/model'
    ? Promise.resolve(response({ status: 'ready', model: current })) : fetch(path, args))
  render(<Analysis />)
  const sample = await choose()
  fireEvent.click(sample)
  await selected()
  fireEvent.click(analyze())
  await waitFor(() => expect(completeAnalysis).toBeTypeOf('function'))
  expect(sample.disabled).toBe(true)
  fireEvent.click(sample)
  completeAnalysis(response(result()))
  const target = await screen.findByRole('button', { name: 'MEL' })
  await waitFor(() => expect(target.disabled).toBe(false))
  fireEvent.click(target)
  await waitFor(() => expect(completeExplanation).toBeTypeOf('function'))
  expect(sample.disabled).toBe(true)
  fireEvent.click(sample)
  expect(fetch.mock.calls.filter(([path]) => path.endsWith('/image'))).toHaveLength(1)
  current = { ...MODEL, modelId: 'b'.repeat(64), fold: 0 }
  completeExplanation(response({ error: { code: 'model_mismatch', message: 'Model changed.' } }, 409))
  await waitFor(() => expect(screen.getAllByText(/Validation set/)).toHaveLength(6))
})

test('groups the six entries by dataset class and exposes their individual provenance', async () => {
  const roles = ['training', 'validation', 'unknown', 'held_out_test', 'training', 'validation']
  const labels = ['Melanoma (MEL)', 'Seborrheic keratosis (SK)', 'Benign nevus (NV)']
  const memberships = ['Training set', 'Validation set', 'Unverified membership', 'Held-out test fold']
  const manifest = examples.map((row, index) => ({ ...row, relationship: roles[index], fold: index % 5 }))
  withGallery({ list: () => response({ examples: manifest }) })
  render(<Analysis />)
  await choose()
  const region = screen.getByRole('region', { name: 'Research gallery' })
  expect(within(region).getByText(/reference annotations/i)).toBeTruthy()
  expect(within(region).getByText(/selection|selecting/i).textContent).toMatch(/preview.*Analyze/i)
  const groups = within(region).getAllByRole('region')
  expect(groups.map(group => group.querySelector('h3').textContent)).toEqual(labels)
  let index = 0
  for (const [groupIndex, group] of groups.entries()) {
    const cards = within(within(group).getByRole('list')).getAllByRole('listitem')
    expect(cards).toHaveLength(2)
    for (const card of cards) {
      const item = manifest[index]
      expect(card).toBeTruthy()
      expect(card.textContent).toContain('Dataset label')
      expect(card.textContent).toContain(labels[groupIndex])
      expect(card.textContent).toContain(item.sourceId)
      expect(card.textContent).toContain(item.source)
      expect(card.textContent).toContain(item.permission)
      expect(card.textContent).toContain(`Outer fold ${item.fold}`)
      expect(card.textContent).toContain(memberships[index % memberships.length])
      expect(within(card).getByRole('button', { name: `Select ${item.sourceId}` })).toBeTruthy()
      const thumbnail = within(card).getByRole('img', { name: `Dermoscopic sample ${item.sourceId}` })
      expect(thumbnail.getAttribute('src')).toBe(item.imageUrl)
      expect(thumbnail.getAttribute('loading')).toBe('lazy')
      index += 1
    }
  }
})

test('keeps a MEL dataset annotation independent from an NV result and links to the current preview', async () => {
  const fixture = { ...examples[0], sourceId: 'ISIC_0000004' }
  const manifest = [fixture, ...examples.slice(1).map((item, index) => ({ ...item, sourceId: `ISIC_FIXTURE_${index}` }))]
  const fetch = withGallery({
    list: () => response({ examples: manifest }),
    analyze: () => response(result({
      classification: { predictedClass: 'NV', scores: [
        { classId: 'MEL', score: 0.1 }, { classId: 'SK', score: 0.2 }, { classId: 'NV', score: 0.7 },
      ] },
      explanation: { status: 'empty', target: 'NV' },
    })),
  })
  render(<Analysis />)
  fireEvent.click(await screen.findByRole('button', { name: 'Select ISIC_0000004' }))
  await selected()
  expect(screen.getByText(/Selected dataset label.*Melanoma/)).toBeTruthy()
  expect(fetch.mock.calls.filter(([path]) => path === '/api/analyze')).toHaveLength(0)
  const link = screen.getByRole('link', { name: 'Go to image preview' })
  const destination = document.getElementById(link.hash.slice(1))
  expect(destination.textContent).toBe('Select an image')
  expect(destination.tabIndex).toBe(-1)
  fireEvent.click(analyze())
  expect((await screen.findByText(/Predicted class/)).textContent).toContain('Benign nevus (NV)')
  expect(screen.getByText(/Selected dataset label.*Melanoma/)).toBeTruthy()
  const [[, request]] = fetch.mock.calls.filter(([path]) => path === '/api/analyze')
  expect(new Uint8Array(await request.body.get('image').arrayBuffer())).toEqual(png())
  fireEvent.click(screen.getByRole('button', { name: 'Remove image' }))
  expect(screen.queryByRole('link', { name: 'Go to image preview' })).toBeNull()
})

test('does not attach a delayed gallery image to a fresh upload after unmount', async () => {
  let pending, signal
  const first = withGallery({ asset: options => {
    signal = options.signal
    return new Promise(resolve => { pending = resolve })
  } })
  const view = render(<Analysis />)
  fireEvent.click(await choose())
  expect(screen.getByText(/Loading ISIC_0000000/).closest('[role="status"]')).toBeTruthy()
  view.unmount()
  expect(signal.aborted).toBe(true)

  const fresh = withGallery({ list: () => response({ error: { message: 'Gallery unavailable.' } }, 503) })
  render(<Analysis />)
  await screen.findByText('Gallery unavailable.')
  const upload = screen.getByLabelText('Dermoscopic image')
  await waitFor(() => expect(upload.disabled).toBe(false))
  fireEvent.change(upload, { target: { files: [file()] } })
  const preview = await selected()
  await act(async () => pending({ ok: true, blob: async () => new Blob([png()]) }))
  expect(await selected()).toBe(preview)
  expect(URL.createObjectURL).toHaveBeenCalledOnce()
  expect(screen.queryByText(/Selected dataset label/)).toBeNull()
  expect([...first.mock.calls, ...fresh.mock.calls].filter(([path]) => path === '/api/analyze')).toHaveLength(0)
})

test('replaces a gallery classification and releases its preview and old map before the next explicit Analyze', async () => {
  const close = vi.fn()
  vi.stubGlobal('createImageBitmap', vi.fn(async () => ({ width: 8, height: 6, close })))
  URL.createObjectURL.mockReturnValueOnce('blob:gallery-preview').mockReturnValueOnce('blob:gallery-map')
    .mockReturnValueOnce('blob:replacement')
  const fetch = withGallery({ analyze: () => response(result({ explanation: {
    status: 'ok', target: 'SK', width: 8, height: 6, pngBase64: Buffer.from(png()).toString('base64'),
  } })) })
  render(<Analysis />)
  fireEvent.click(await choose())
  await selected()
  fireEvent.click(analyze())
  await screen.findByAltText('Grad-CAM attribution map')
  expect(close).toHaveBeenCalledOnce()
  fireEvent.click(screen.getByRole('button', { name: 'Select ISIC_0000002' }))
  expect((await selected()).getAttribute('src')).toBe('blob:replacement')
  expect(URL.revokeObjectURL.mock.calls.flat()).toEqual(['blob:gallery-preview', 'blob:gallery-map'])
  expect(screen.queryByRole('table', { name: 'Model scores' })).toBeNull()
  expect(screen.queryByAltText('Grad-CAM attribution map')).toBeNull()
  expect(fetch.mock.calls.filter(([path]) => path === '/api/analyze')).toHaveLength(1)
})
