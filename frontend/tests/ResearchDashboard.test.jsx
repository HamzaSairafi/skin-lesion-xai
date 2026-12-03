import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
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
    ['deletion', 'insertion', 'deletion_random', 'insertion_random'].flatMap((curve, series) =>
      [0, 1].map((fraction) => ({ classId, curve, fraction, p: (2 * series + fraction + 1) / 10 })),
    ),
  )),
  sanity: ok(classes.flatMap((classId) => blocks.map((block) => ({
    classId, block, spearman: -0.12, ssim: 0.35, empty: 0.22, n: 100,
  })))),
}

const respond = (data) => ({ ok: true, json: async () => data })
const table = (name) => within(screen.getByRole('table', { name }))
const openDetails = (name) => fireEvent.click(screen.getByText(name, { selector: 'summary' }))
const waitForResults = () => screen.findByText('Mean macro AUC')

test('renders historical results, references and limitations after loading', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(respond(payload)))
  render(<Shell pathname="/research" />)
  expect(screen.getByRole('status').textContent).toMatch(/loading/i)
  expect((await screen.findByRole('heading', { name: /historical run 3/i }))).toBeTruthy()
  expect(screen.getByText(/five-fold cross-validation/i)).toBeTruthy()
  await waitForResults()
  openDetails('Fold-level classification results')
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
  openDetails('Localization data by class')
  const localization = table('Localization by class')
  expect(localization.getByText('Energy-based pointing game')).toBeTruthy()
  expect(localization.getByText('Centered Gaussian energy')).toBeTruthy()
  expect(localization.getAllByText('0.3500')).toHaveLength(3)
  expect(screen.getByText(/centered Gaussian has higher IoU.*all three classes/i)).toBeTruthy()
  expect(screen.getByText(/higher values indicate greater localization agreement/i)).toBeTruthy()
  openDetails('Faithfulness AUC details')
  expect(table('Faithfulness AUC by class').getAllByText('0.2100')).toHaveLength(3)
  expect(screen.getByText(/lower deletion AUC and higher insertion AUC/i)).toBeTruthy()
  expect(screen.getByText(/SK deletion AUC is worse than random ordering/i)).toBeTruthy()
  const charts = screen.getAllByRole('img', { name: /curves for/i })
  expect(charts).toHaveLength(3)
  expect(screen.getAllByRole('img', {
    name: /curves for/i,
    description: /fraction of pixels perturbed.*mean target score.*random ordering/i,
  })).toHaveLength(3)
  for (const chart of charts) {
    const lines = [...chart.querySelectorAll('polyline')]
    expect(lines.map(line => line.getAttribute('data-series'))).toEqual([
      'deletion', 'deletion_random', 'insertion', 'insertion_random',
    ])
    expect(lines.every(line => !line.hasAttribute('aria-label'))).toBe(true)
    expect(lines.every(line => line.getAttribute('points').startsWith('54,'))).toBe(true)
    expect(lines.every(line => line.getAttribute('points').split(' ')[1].startsWith('334,'))).toBe(true)
  }
  expect(screen.getAllByText('Random deletion').length).toBeGreaterThan(0)
  expect(screen.getAllByText('Random insertion').length).toBeGreaterThan(0)
  openDetails('Randomization results by class and stage')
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
  if (role === 'table') openDetails('Faithfulness AUC details')
  expect(screen.getByRole(role, { name: available })).toBeTruthy()
  expect(screen.queryByRole(role === 'img' ? 'table' : 'img', { name: missing })).toBeNull()
  openDetails('Localization data by class')
  expect(screen.getByRole('table', { name: 'Localization by class' })).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Retry' }))
  await waitFor(() => expect(screen.queryByRole('alert')).toBeNull())
  if (role === 'img') openDetails('Faithfulness AUC details')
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
  let finishResearch
  const fetch = vi.fn((url) => url === '/api/research'
    ? new Promise((finish) => { finishResearch = finish })
    : Promise.reject(new TypeError('offline')))
  vi.stubGlobal('fetch', fetch)
  const { rerender } = render(<Shell pathname="/research" />)
  expect(screen.getByRole('status')).toBeTruthy()
  rerender(<Shell pathname="/" />)
  expect(fetch.mock.calls[0][1].signal.aborted).toBe(true)
  await act(async () => finishResearch(respond(payload)))
  expect(screen.getByRole('heading', { name: 'Image analysis' })).toBeTruthy()
  expect(screen.queryByText(/historical run 3/i)).toBeNull()
})

test('identifies sources and distinguishes fold and image aggregations', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(respond(payload)))
  render(<Shell pathname="/research" />)
  await waitForResults()
  fireEvent.click(screen.getByText('Sources and methodology'))
  const sources = within(screen.getByText('Sources and methodology').closest('details'))
  expect(sources.getByText('results/run3/summary.csv')).toBeTruthy()
  expect(sources.getByText('results/gradcam_run3/curves_mean.csv')).toBeTruthy()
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
  openDetails('Fold-level classification results')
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
  await waitForResults()
  openDetails('Fold-level classification results')
  expect(screen.getByRole('table', { name: 'Classification performance by fold' })).toBeTruthy()
})

test('keeps key historical findings visible while native disclosures are closed', async () => {
  const fetch = vi.fn().mockResolvedValue(respond(payload))
  vi.stubGlobal('fetch', fetch)
  const { container } = render(<Shell pathname="/research" />)
  await waitForResults()
  expect(screen.getAllByRole('heading', { level: 2 }).map((heading) => heading.textContent)).toEqual([
    'Classification performance', 'Localization evaluation', 'Faithfulness evaluation',
    'Cascading model-randomization sanity checks',
  ])
  expect(screen.getByRole('region', { name: /historical run 3/i })).toBeTruthy()
  expect(screen.getByText(/centered Gaussian has higher IoU.*all three classes/i).closest('details')).toBeNull()
  expect(screen.getByText(/SK deletion AUC is worse than random ordering/i).closest('details')).toBeNull()
  expect(screen.getByText(/academic measurements.*clinical validity/i).closest('details')).toBeNull()
  expect(container.querySelectorAll('details')).toHaveLength(6)
  expect(container.querySelectorAll('details[open]')).toHaveLength(0)
  expect(screen.getAllByRole('img', { name: /curves for/i })).toHaveLength(3)
  const summary = screen.getByText('Faithfulness curve data by class', { selector: 'summary' })
  fireEvent.click(summary)
  expect(summary.parentElement.open).toBe(true)
  for (const name of ['Melanoma (MEL)', 'Seborrheic keratosis (SK)', 'Benign nevus (NV)']) {
    const curveTable = table(`Faithfulness curve values for ${name}`)
    expect(curveTable.getAllByRole('columnheader').map((header) => header.textContent)).toEqual([
      'Fraction of pixels perturbed', 'Grad-CAM deletion', 'Random deletion', 'Grad-CAM insertion', 'Random insertion',
    ])
    expect(curveTable.getAllByRole('rowheader').map((header) => header.textContent)).toEqual(['0', '1'])
    expect(curveTable.getAllByRole('cell').map((cell) => cell.textContent)).toEqual([
      '0.1', '0.5', '0.3', '0.7', '0.2', '0.6', '0.4', '0.8',
    ])
  }
  fireEvent.click(summary)
  expect(summary.parentElement.open).toBe(false)
  expect(fetch.mock.calls.map(([url]) => url)).toEqual(['/api/research'])
})

test('invalidates a departed request even when its controller cannot abort', async () => {
  const controller = new AbortController()
  const abort = vi.spyOn(controller, 'abort').mockImplementation(() => {})
  const NativeController = AbortController
  vi.stubGlobal('AbortController', function () {
    return abort.mock.calls.length ? new NativeController() : controller
  })
  let finishOld
  const readOldExperiment = vi.fn(() => 'run3')
  const oldPayload = { ...payload, get experiment() { return readOldExperiment() } }
  vi.stubGlobal('fetch', vi.fn()
    .mockImplementationOnce(() => new Promise((resolve) => { finishOld = resolve }))
    .mockResolvedValueOnce(respond(payload)))
  const oldVisit = render(<Shell pathname="/research" />)
  oldVisit.unmount()
  expect(abort).toHaveBeenCalledOnce()
  expect(controller.signal.aborted).toBe(false)
  render(<Shell pathname="/research" />)
  await waitForResults()
  await act(async () => finishOld(respond(oldPayload)))
  expect(readOldExperiment).not.toHaveBeenCalled()
  expect(screen.getByText('Mean accuracy').nextElementSibling.textContent).toBe('75.12%')
  expect(screen.queryByRole('status')).toBeNull()
})
