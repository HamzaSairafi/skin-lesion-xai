import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, expect, test, vi } from 'vitest'
import { Analysis } from '../src/Analysis.jsx'
import { backend, browserMocks, file, MODEL, png, response, result } from './analysisFixtures.js'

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

const posts = requests => requests.mock.calls.filter(([, options]) => options?.method === 'POST')
const dropArea = () => screen.getByRole('region', { name: 'Select an image' })
const preview = () => screen.getByRole('img', { name: 'Selected image preview' })
const analyze = () => fireEvent.click(screen.getByRole('button', { name: 'Analyze' }))
const remove = () => screen.getByRole('button', { name: 'Remove image' })

test('browsing and canceling replacement keep the current preview and do not submit', async () => {
  const requests = backend()
  render(<Analysis />)
  const input = screen.getByLabelText('Dermoscopic image')
  const browse = vi.spyOn(input, 'click')
  const browseButton = screen.getByRole('button', { name: 'Browse files' })
  await waitFor(() => expect(browseButton.disabled).toBe(false))
  fireEvent.click(browseButton)
  expect(browse).toHaveBeenCalledOnce()
  await select()
  const current = preview()
  fireEvent.click(screen.getByRole('button', { name: 'Replace image' }))
  expect(browse).toHaveBeenCalledTimes(2)
  fireEvent.change(input, { target: { files: [] } })
  expect(preview()).toBe(current)
  expect(URL.revokeObjectURL).not.toHaveBeenCalled()
  expect(posts(requests)).toHaveLength(0)
})

test('rejects multiple dropped files without replacing the preview or result', async () => {
  const requests = backend()
  render(<Analysis />)
  await select()
  analyze()
  const scores = await screen.findByRole('table', { name: 'Model scores' })
  const current = preview()
  expect(fireEvent.drop(dropArea(), { dataTransfer: { files: [file(), file()] } })).toBe(false)
  expect((await screen.findByRole('alert')).textContent).toMatch(/one image/i)
  expect(preview()).toBe(current)
  expect(screen.getByRole('table', { name: 'Model scores' })).toBe(scores)
  expect(URL.revokeObjectURL).not.toHaveBeenCalled()
  expect(posts(requests)).toHaveLength(1)
})

test('drops, replaces and removes images before submission, then releases the preview and explanation', async () => {
  vi.stubGlobal('createImageBitmap', vi.fn(async () => ({ width: 8, height: 6, close: vi.fn() })))
  URL.createObjectURL.mockReturnValueOnce('blob:first').mockReturnValueOnce('blob:second')
    .mockReturnValueOnce('blob:map')
  const explanation = { status: 'ok', target: 'SK', width: 8, height: 6, pngBase64: Buffer.from(png()).toString('base64') }
  const requests = backend({ analyze: () => response(result({ explanation })) })
  render(<Analysis />)
  await select()
  fireEvent.drop(dropArea(), { dataTransfer: { files: [file(png(), 'replacement.png')] } })
  await waitFor(() => expect(preview().getAttribute('src')).toBe('blob:second'))
  expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:first')
  expect(posts(requests)).toHaveLength(0)
  analyze()
  await screen.findByAltText('Grad-CAM attribution map')
  const [[, { body }]] = posts(requests)
  expect(new Uint8Array(await body.get('image').arrayBuffer())).toEqual(png())
  fireEvent.click(remove())
  expect(screen.queryByAltText('Selected image preview')).toBeNull()
  expect(screen.queryByRole('table', { name: 'Model scores' })).toBeNull()
  expect(screen.queryByAltText('Grad-CAM attribution map')).toBeNull()
  expect(URL.revokeObjectURL.mock.calls.flat()).toEqual(['blob:first', 'blob:second', 'blob:map'])
  expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Browse files' }))
  expect(posts(requests)).toHaveLength(1)
})

test('admits only one candidate during rapid preparation and locks selection during Analyze', async () => {
  let finishRead, finishAnalysis
  const candidate = file()
  const signature = candidate.slice(0, 8)
  vi.spyOn(candidate, 'slice').mockImplementationOnce(() => ({
    arrayBuffer: () => new Promise(resolve => { finishRead = resolve }),
  }))
  const requests = backend({ analyze: () => new Promise(resolve => { finishAnalysis = resolve }) })
  render(<Analysis />)
  const input = screen.getByLabelText('Dermoscopic image')
  await waitFor(() => expect(input.disabled).toBe(false))
  act(() => {
    fireEvent.drop(dropArea(), { dataTransfer: { files: [candidate] } })
    fireEvent.change(input, { target: { files: [file()] } })
    fireEvent.drop(dropArea(), { dataTransfer: { files: [file()] } })
  })
  expect(await screen.findByText(/preparing preview/i)).toBeTruthy()
  expect(URL.createObjectURL).not.toHaveBeenCalled()
  expect(posts(requests)).toHaveLength(0)
  finishRead(await signature.arrayBuffer())
  await screen.findByAltText('Selected image preview')
  expect(URL.createObjectURL).toHaveBeenCalledOnce()
  act(() => { analyze(); analyze() })
  await waitFor(() => expect(posts(requests)).toHaveLength(1))
  expect(remove().disabled).toBe(true)
  expect(screen.getByRole('button', { name: 'Replace image' }).disabled).toBe(true)
  fireEvent.drop(dropArea(), { dataTransfer: { files: [file()] } })
  expect(URL.revokeObjectURL).not.toHaveBeenCalled()
  finishAnalysis(response(result()))
  await screen.findByRole('table', { name: 'Model scores' })
  expect(remove().disabled).toBe(false)
  expect(posts(requests)).toHaveLength(1)
})

test('a delayed Analyze reply cannot change a fresh mount', async () => {
  let finish, signal
  backend({ analyze: options => {
    signal = options.signal
    return new Promise(resolve => { finish = resolve })
  } })
  const old = render(<Analysis />)
  await select()
  analyze()
  await waitFor(() => expect(signal).toBeDefined())
  old.unmount()
  render(<Analysis />)
  await select()
  await act(async () => finish(response(result())))
  expect(signal.aborted).toBe(true)
  expect(URL.revokeObjectURL).toHaveBeenCalledTimes(1)
  expect(screen.queryByRole('table', { name: 'Model scores' })).toBeNull()
  expect(preview()).toBeTruthy()
})

test('a same-turn Analyze cannot submit an image just removed', async () => {
  const requests = backend()
  render(<Analysis />)
  await select()
  const submit = screen.getByRole('button', { name: 'Analyze' })
  await act(async () => {
    fireEvent.click(remove())
    fireEvent.click(submit)
  })
  expect(screen.queryByAltText('Selected image preview')).toBeNull()
  expect(posts(requests)).toHaveLength(0)
})

test('closes a late initial attribution bitmap without attaching a map to a fresh mount', async () => {
  let finish, signal
  const bitmap = { width: 8, height: 6, close: vi.fn() }
  vi.stubGlobal('createImageBitmap', vi.fn(() => new Promise(resolve => { finish = resolve })))
  backend({ analyze: options => {
    signal = options.signal
    return response(result({ explanation: {
      status: 'ok', target: 'SK', width: 8, height: 6, pngBase64: Buffer.from(png()).toString('base64'),
    } }))
  } })
  const old = render(<Analysis />)
  await select()
  analyze()
  await waitFor(() => expect(finish).toBeTypeOf('function'))
  old.unmount()
  render(<Analysis />)
  await select()
  await act(async () => finish(bitmap))
  expect(signal.aborted).toBe(true)
  expect(bitmap.close).toHaveBeenCalledOnce()
  expect(URL.createObjectURL).toHaveBeenCalledTimes(2)
  expect(URL.revokeObjectURL).toHaveBeenCalledTimes(1)
  expect(screen.queryByAltText('Grad-CAM attribution map')).toBeNull()
})

test('shows an honest empty result, then matches neutral indicators to ordered scores and model metadata', async () => {
  let finishExplanation
  backend({ explain: () => new Promise(resolve => { finishExplanation = resolve }) })
  render(<Analysis />)
  expect(screen.getByText(/results appear after you analyze/i)).toBeTruthy()
  expect(screen.queryByRole('table', { name: 'Model scores' })).toBeNull()
  await select()
  analyze()
  const rows = within(await screen.findByRole('table', { name: 'Model scores' })).getAllByRole('row').slice(1)
  expect(rows.map(row => row.textContent)).toEqual([
    'Melanoma (MEL)0.2000', 'Seborrheic keratosis (SK)0.6000', 'Benign nevus (NV)0.2000',
  ])
  expect(rows.map(row => row.querySelector('meter').value)).toEqual([0.2, 0.6, 0.2])
  expect(rows.every(row => row.querySelector('meter').min === 0 && row.querySelector('meter').max === 1)).toBe(true)
  expect(screen.getByText(MODEL.modelId)).toBeTruthy()
  expect(screen.getByText('CPU')).toBeTruthy()
  expect(screen.getByText(MODEL.runId, { exact: true })).toBeTruthy()
  const announcement = screen.getByText('Classification ready: Seborrheic keratosis (SK).')
  fireEvent.click(screen.getByRole('button', { name: 'MEL' }))
  await waitFor(() => expect(finishExplanation).toBeTypeOf('function'))
  expect(announcement.textContent).toBe('Classification ready: Seborrheic keratosis (SK).')
  await act(async () => finishExplanation(response({
    modelId: MODEL.modelId, imageId: result().imageId, explanation: { status: 'empty', target: 'MEL' },
  })))
  expect(announcement.textContent).toBe('Classification ready: Seborrheic keratosis (SK).')
})
