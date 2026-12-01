import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, expect, test, vi } from 'vitest'
import { Analysis } from '../src/Analysis.jsx'
import { backend, browserMocks, file, MODEL, response, result } from './analysisFixtures.js'

beforeEach(browserMocks)

async function select(image = file()) {
  const input = screen.getByLabelText('Dermoscopic image')
  await waitFor(() => expect(input.disabled).toBe(false))
  fireEvent.change(input, { target: { files: [image] } })
  await screen.findByRole('img', { name: 'Selected image preview' })
  return input
}

test('previews before explicit submission and shows ordered model scores and identity', async () => {
  const fetch = backend()
  render(<Analysis />)
  const button = screen.getByRole('button', { name: 'Analyze' })
  expect(button.disabled).toBe(true)
  expect(screen.getByText(/academic research/i)).toBeTruthy()
  expect(screen.getByText(/only dermoscopic/i)).toBeTruthy()
  expect(screen.getByText(/not a medical diagnosis/i)).toBeTruthy()
  expect(screen.getByText(/arbitrary skin conditions/i)).toBeTruthy()
  await select()
  expect(screen.getByText(MODEL.label)).toBeTruthy()
  expect(fetch.mock.calls.some(([, options]) => options?.method === 'POST')).toBe(false)
  fireEvent.click(button)
  const rows = within(await screen.findByRole('table', { name: 'Model scores' })).getAllByRole('row')
  expect(rows.slice(1).map(row => row.textContent)).toEqual([
    'Melanoma (MEL)0.2000', 'Seborrheic keratosis (SK)0.6000', 'Benign nevus (NV)0.2000',
  ])
  expect(screen.getByText(/Predicted class/).textContent).toContain('Seborrheic keratosis (SK)')
  expect(fetch.mock.calls.find(([, options]) => options?.method === 'POST')[1].body.get('image').name).toBe('image.png')
  expect(button.disabled).toBe(false)
})

test('locks controls during analysis and retries a failure manually', async () => {
  let release
  const request = vi.fn().mockImplementationOnce(() => new Promise(resolve => { release = resolve }))
    .mockImplementation(() => response(result()))
  backend({ analyze: request })
  render(<Analysis />)
  const input = await select()
  const button = screen.getByRole('button', { name: 'Analyze' })
  fireEvent.click(button)
  await waitFor(() => expect(request).toHaveBeenCalledTimes(1))
  expect(input.disabled).toBe(true)
  expect(screen.getByRole('button', { name: /analyzing/i }).disabled).toBe(true)
  release(response({ error: { code: 'inference_failed', message: 'Analysis failed.' } }, 500))
  expect((await screen.findByRole('alert')).textContent).toBe('Analysis failed.')
  expect(input.disabled).toBe(false)
  fireEvent.click(screen.getByRole('button', { name: 'Retry analysis' }))
  await screen.findByRole('table', { name: 'Model scores' })
})

test('retains verified scores when the initial explanation fails', async () => {
  backend({ analyze: () => response(result({ explanation: {
    status: 'error', target: 'SK', error: { code: 'explanation_failed', message: 'Explanation failed.' },
  } })) })
  render(<Analysis />)
  await select()
  fireEvent.click(screen.getByRole('button', { name: 'Analyze' }))
  await screen.findByRole('table', { name: 'Model scores' })
  expect((await screen.findByRole('alert')).textContent).toBe('Explanation failed.')
})
test.each([
  [result({ imageId: 'b'.repeat(64) })],
  [result({ model: { ...MODEL, modelId: 'b'.repeat(64) } })],
  [result({ classification: { ...result().classification, scores: [...result().classification.scores].reverse() } })],
  [result({ classification: { ...result().classification, predictedClass: 'NV' } })],
  [result({ classification: { ...result().classification, scores: result().classification.scores.map(row => ({ ...row, score: Infinity })) } })],
  [{}],
])('rejects malformed, unordered or mismatched results', async (body) => {
  backend({ analyze: () => response(body) })
  render(<Analysis />)
  await select()
  fireEvent.click(screen.getByRole('button', { name: 'Analyze' }))
  await screen.findByRole('alert')
  expect(screen.queryByRole('table')).toBeNull()
})

test('image replacement clears old results and revokes preview URLs', async () => {
  backend()
  const view = render(<Analysis />)
  await select()
  fireEvent.click(screen.getByRole('button', { name: 'Analyze' }))
  await screen.findByRole('table')
  await select(file(undefined, 'second.png'))
  expect(screen.queryByRole('table')).toBeNull()
  expect(URL.revokeObjectURL).toHaveBeenCalledTimes(1)
  view.unmount()
  expect(URL.revokeObjectURL).toHaveBeenCalledTimes(2)
})

test('unmount aborts a pending request and discards its delayed completion', async () => {
  let pending, activeSignal
  backend({ analyze: ({ signal }) => {
    activeSignal = signal
    return new Promise(resolve => { pending = resolve })
  } })
  const view = render(<Analysis />)
  await select()
  fireEvent.click(screen.getByRole('button', { name: 'Analyze' }))
  await waitFor(() => expect(activeSignal).toBeTruthy())
  view.unmount()
  pending(response(result()))
  expect(activeSignal.aborted).toBe(true)
  expect(screen.queryByRole('table')).toBeNull()
  expect(URL.revokeObjectURL).toHaveBeenCalledTimes(1)
})

test('an unavailable model leaves the preview available and disables submission', async () => {
  const requests = backend({ model: { status: 'unavailable', error: { code: 'model_missing', message: 'Model missing.' } } })
  render(<Analysis />)
  await select()
  expect(screen.getByText('Model missing.')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Analyze' }))
  expect(requests.mock.calls.some(([, options]) => options?.method === 'POST')).toBe(false)
})

test('shows unavailable limits, unavailable model and backend errors distinctly', async () => {
  backend({ limits: null, model: { status: 'unavailable', error: { code: 'model_missing', message: 'Model missing.' } } })
  const view = render(<Analysis />)
  await screen.findByText('Model missing.')
  expect(screen.getByText(/upload limits are unavailable/i)).toBeTruthy()
  expect(screen.getByLabelText('Dermoscopic image').disabled).toBe(true)
  view.unmount()
  vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('offline')))
  render(<Analysis />)
  expect((await screen.findByRole('alert')).textContent).toBe('Cannot reach the LesionCAM backend.')
})
