import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { Shell } from '../src/Shell.jsx'

const classes = ['MEL', 'SK', 'NV']
const blocks = ['fc', 'layer4', 'layer3', 'layer2', 'layer1', 'conv1']
const ok = (rows) => ({ status: 'ok', rows })
const payload = {
  experiment: 'run3',
  foldCount: 5,
  classification: ok(['0', '1', '2', '3', '4', 'mean', 'std'].map((row) => ({
    row, macro_auc: 0.8911, accuracy: 0.7512, balanced_accuracy: 0.7373,
    byClass: classes.map((classId) => ({ classId, auc: 0.8123, recall: 0.6543 })),
  }))),
  localization: ok(classes.map((classId) => ({
    classId, n: 100, energy: 0.52, iou: 0.28, centre_energy: 0.42, centre_iou: 0.35,
  }))),
  faithfulness: ok(classes.map((classId) => ({
    classId, n: 100, deletion_auc: 0.38, deletion_random_auc: 0.21,
    insertion_auc: 0.84, insertion_random_auc: 0.61,
  }))),
  curves: ok(classes.flatMap((classId) =>
    ['deletion', 'insertion', 'deletion_random', 'insertion_random'].flatMap((curve) =>
      [0, 1].map((fraction) => ({ classId, curve, fraction, p: 0.6 })),
    ),
  )),
  sanity: ok(classes.flatMap((classId) => blocks.map((block) => ({
    classId, block, spearman: -0.12, ssim: 0.35, empty: 0.22, n: 100,
  })))),
}

const respond = (data) => ({ ok: true, json: async () => data })
const table = (name) => within(screen.getByRole('table', { name }))

test('renders historical results, references and limitations after loading', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(respond(payload)))
  render(<Shell pathname="/research" />)
  expect(screen.getByRole('status').textContent).toMatch(/loading/i)
  expect((await screen.findByRole('heading', { name: /historical run 3/i }))).toBeTruthy()
  expect(screen.getByText(/five-fold cross-validation/i)).toBeTruthy()
  const classification = table('Classification performance by fold')
  expect(classification.getAllByRole('row')).toHaveLength(8)
  expect(classification.getByText('Fold mean')).toBeTruthy()
  expect(classification.getByText('Standard deviation')).toBeTruthy()
  expect(classification.getByText('Melanoma (MEL) recall')).toBeTruthy()
  expect(classification.getByText('Seborrheic keratosis (SK) AUC')).toBeTruthy()
  expect(classification.getByText('Benign nevus (NV) recall')).toBeTruthy()
  expect(classification.getAllByText('0.8123')).toHaveLength(21)
  expect(classification.getAllByText('65.43%')).toHaveLength(21)
  expect(screen.getByText('Mean macro AUC').nextElementSibling.textContent).toBe('0.8911')
  expect(screen.getByText('Mean accuracy').nextElementSibling.textContent).toBe('75.12%')
  expect(screen.getByText('Mean balanced accuracy').nextElementSibling.textContent).toBe('73.73%')
  const localization = table('Localization by class')
  expect(localization.getByText('Energy-based pointing game')).toBeTruthy()
  expect(localization.getByText('Centered Gaussian energy')).toBeTruthy()
  expect(localization.getAllByText('0.3500')).toHaveLength(3)
  expect(screen.getByText(/centered Gaussian has higher IoU.*all three classes/i)).toBeTruthy()
  expect(screen.getByText(/higher values indicate greater localization agreement/i)).toBeTruthy()
  expect(table('Faithfulness AUC by class').getAllByText('0.2100')).toHaveLength(3)
  expect(screen.getByText(/lower deletion AUC and higher insertion AUC/i)).toBeTruthy()
  expect(screen.getByText(/SK deletion AUC is worse than random ordering/i)).toBeTruthy()
  expect(screen.getAllByRole('img', { name: /curves for/i })).toHaveLength(3)
  expect(screen.getAllByText('Random deletion').length).toBeGreaterThan(0)
  expect(screen.getAllByText('Random insertion').length).toBeGreaterThan(0)
  const sanity = table('Cascading model randomization by class')
  expect(sanity.getAllByRole('row')).toHaveLength(19)
  for (const block of blocks) expect(sanity.getAllByText(block)).toHaveLength(3)
  expect(sanity.getAllByText('-0.1200')).toHaveLength(18)
  expect(sanity.getAllByText('22.00%')).toHaveLength(18)
  expect(screen.getByText(/sensitivity to learned model weights/i)).toBeTruthy()
  expect(screen.getByText(/separate from the reproduced checkpoint/i)).toBeTruthy()
  expect(screen.getByText(/academic measurements.*clinical validity/i)).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Analysis' }).getAttribute('href')).toBe('/')
})

test.each([
  ['faithfulness', 'Faithfulness AUC by class', 'Curves for Melanoma (MEL)', 'img'],
  ['curves', 'Curves for Melanoma (MEL)', 'Faithfulness AUC by class', 'table'],
])('preserves other results when %s fails and retries', async (section, missing, available, role) => {
  const fetch = vi.fn().mockResolvedValueOnce(respond({
    ...payload,
    [section]: { status: 'error', error: { code: 'result_missing', message: 'Source file is missing.' } },
  })).mockResolvedValueOnce(respond(payload))
  vi.stubGlobal('fetch', fetch)
  render(<Shell pathname="/research" />)
  expect((await screen.findByRole('alert')).textContent).toMatch(/source file is missing/i)
  expect(screen.getByRole(role, { name: available })).toBeTruthy()
  expect(screen.queryByRole(role === 'img' ? 'table' : 'img', { name: missing })).toBeNull()
  expect(screen.getByRole('table', { name: 'Localization by class' })).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Retry' }))
  await waitFor(() => expect(screen.queryByRole('alert')).toBeNull())
  expect(screen.getByRole(role === 'img' ? 'table' : 'img', { name: missing })).toBeTruthy()
  expect(fetch).toHaveBeenCalledTimes(2)
})

test('shows backend unavailability with a retry action', async () => {
  vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('offline')))
  render(<Shell pathname="/research" />)
  expect((await screen.findByRole('alert')).textContent).toMatch(/cannot reach/i)
  expect(screen.getByRole('button', { name: 'Retry' })).toBeTruthy()
})

test('aborts the old request when leaving the dashboard', async () => {
  let resolve
  const fetch = vi.fn(() => new Promise((finish) => { resolve = finish }))
  vi.stubGlobal('fetch', fetch)
  const { rerender } = render(<Shell pathname="/research" />)
  expect(screen.getByRole('status')).toBeTruthy()
  rerender(<Shell pathname="/" />)
  expect(fetch.mock.calls[0][1].signal.aborted).toBe(true)
  resolve(respond(payload))
  expect(screen.getByRole('heading', { name: 'Image analysis' })).toBeTruthy()
  expect(screen.queryByText(/historical run 3/i)).toBeNull()
})

test('identifies sources and distinguishes fold and image aggregations', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(respond(payload)))
  render(<Shell pathname="/research" />)
  await screen.findByRole('table', { name: 'Classification performance by fold' })
  fireEvent.click(screen.getByText('Sources and methodology'))
  expect(screen.getByText('results/run3/summary.csv')).toBeTruthy()
  expect(screen.getByText('results/gradcam_run3/curves_mean.csv')).toBeTruthy()
  expect(screen.getByText(/across five test folds/i)).toBeTruthy()
  expect(screen.getByText(/over held-out images grouped by ground-truth class/i)).toBeTruthy()
})

test('labels retained results when a refresh fails and clears the label on recovery', async () => {
  const fetch = vi.fn()
    .mockResolvedValueOnce(respond({ ...payload, curves: {
      status: 'error', error: { code: 'result_missing', message: 'Curves unavailable.' },
    } }))
    .mockRejectedValueOnce(new TypeError('offline'))
    .mockResolvedValueOnce(respond(payload))
  vi.stubGlobal('fetch', fetch)
  render(<Shell pathname="/research" />)
  await screen.findByText('Curves unavailable.')
  fireEvent.click(screen.getByRole('button', { name: 'Retry' }))
  expect(await screen.findByText(/previously loaded results/i)).toBeTruthy()
  expect(screen.getByRole('table', { name: 'Classification performance by fold' })).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Retry' }))
  await waitFor(() => expect(screen.queryByText(/previously loaded results/i)).toBeNull())
})

test.each([
  { ...payload, experiment: 'different' },
  { ...payload, classification: ok([]) },
  { ...payload, localization: ok([{ classId: 'MEL', n: 100, energy: 'invalid' }]) },
  { ...payload, sanity: { status: 'error' } },
])('handles malformed responses and allows retry', async (malformed) => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(respond(malformed))
    .mockResolvedValueOnce(respond(payload)))
  render(<Shell pathname="/research" />)
  expect((await screen.findByRole('alert')).textContent).toMatch(/unexpected research response/i)
  fireEvent.click(screen.getByRole('button', { name: 'Retry' }))
  expect(await screen.findByRole('table', { name: 'Classification performance by fold' })).toBeTruthy()
})
