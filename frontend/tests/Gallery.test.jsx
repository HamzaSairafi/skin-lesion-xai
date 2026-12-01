import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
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
