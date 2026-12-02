import { useEffect, useState } from 'react'
import { apiJson } from './api.js'
import './research.css'

const classes = {
  MEL: 'Melanoma (MEL)',
  SK: 'Seborrheic keratosis (SK)',
  NV: 'Benign nevus (NV)',
}
const curveStyles = {
  deletion: ['Grad-CAM deletion', '#124b91', undefined],
  deletion_random: ['Random deletion', '#124b91', '6 4'],
  insertion: ['Grad-CAM insertion', '#9a4318', undefined],
  insertion_random: ['Random insertion', '#9a4318', '6 4'],
}

const decimal = (value) => value.toFixed(4)
const percent = (value) => `${(value * 100).toFixed(2)}%`
const classIds = Object.keys(classes)
const fields = (row, names) => row != null && names.every((name) => Number.isFinite(row[name]))
const ordered = (rows, key, expected) => Array.isArray(rows) && rows.length === expected.length &&
  rows.every((row, index) => row?.[key] === expected[index])

function verifyResearch(data) {
  // Check fields the renderers read. Completeness and metric ranges are validated by Flask.
  const validators = {
    classification: (rows) => ordered(rows, 'row', ['0', '1', '2', '3', '4', 'mean', 'std']) &&
      rows.every((row) => fields(row, ['macro_auc', 'accuracy', 'balanced_accuracy']) &&
        ordered(row.byClass, 'classId', classIds) &&
        row.byClass.every((item) => fields(item, ['auc', 'recall']))),
    localization: (rows) => ordered(rows, 'classId', classIds) &&
      rows.every((row) => fields(row, ['n', 'energy', 'iou', 'centre_energy', 'centre_iou'])),
    faithfulness: (rows) => ordered(rows, 'classId', classIds) &&
      rows.every((row) => fields(row, ['n', 'deletion_auc', 'deletion_random_auc', 'insertion_auc', 'insertion_random_auc'])),
    curves: (rows) => rows.length > 0 && rows.every((row) => fields(row, ['fraction', 'p']) &&
      classIds.includes(row.classId) && Object.hasOwn(curveStyles, row.curve)),
    sanity: (rows) => rows.length > 0 && rows.every((row) => fields(row, ['n', 'spearman', 'ssim', 'empty']) &&
      classIds.includes(row.classId) && ['fc', 'layer4', 'layer3', 'layer2', 'layer1', 'conv1'].includes(row.block)),
  }
  const valid = data?.experiment === 'run3' && data.foldCount === 5 &&
    Object.entries(validators).every(([key, validate]) => {
      const section = data[key]
      if (section?.status === 'error') {
        return ['result_missing', 'result_malformed'].includes(section.error?.code) &&
          typeof section.error.message === 'string' && section.error.message.trim() !== ''
      }
      return section?.status === 'ok' && Array.isArray(section.rows) && validate(section.rows)
    })
  if (!valid) throw new Error('Unexpected research response. Retry to reload the historical results.')
  return data
}

function ResultsTable({ title, columns, rows }) {
  return (
    <div className="research-table" role="region" aria-label={title} tabIndex={0}>
      <table>
        <caption>{title}</caption>
        <thead><tr>{columns.map((label) => <th key={label} scope="col">{label}</th>)}</tr></thead>
        <tbody>
          {rows.map(([label, ...values]) => (
            <tr key={label.key ?? label}>
              <th scope="row">{label}</th>
              {values.map((value, index) => <td key={columns[index + 1]}>{value}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function SectionResult({ data, children }) {
  return data.status === 'ok' ? children(data.rows) : <p role="alert">{data.error.message}</p>
}

function Classification({ rows }) {
  const mean = rows.find(({ row }) => row === 'mean')
  const classColumns = Object.values(classes).flatMap((name) => [`${name} AUC`, `${name} recall`])
  return (
    <>
      <dl className="research-means">
        <div><dt>Mean macro AUC</dt><dd>{decimal(mean.macro_auc)}</dd></div>
        <div><dt>Mean accuracy</dt><dd>{percent(mean.accuracy)}</dd></div>
        <div><dt>Mean balanced accuracy</dt><dd>{percent(mean.balanced_accuracy)}</dd></div>
      </dl>
      <p>AUC is shown on a 0–1 scale. Accuracy, balanced accuracy and recall are percentages.
        The mean and standard deviation summarize the five held-out folds.</p>
      <ResultsTable title="Classification performance by fold"
        columns={['Fold', 'Macro AUC', 'Accuracy', 'Balanced accuracy', ...classColumns]}
        rows={rows.map((row) => [
          { mean: 'Fold mean', std: 'Standard deviation' }[row.row] ?? `Fold ${row.row}`,
          decimal(row.macro_auc), percent(row.accuracy), percent(row.balanced_accuracy),
          ...row.byClass.flatMap(({ auc, recall }) => [decimal(auc), percent(recall)]),
        ])}
      />
    </>
  )
}

function Localization({ rows }) {
  return (
    <>
      <p>Higher values indicate greater localization agreement with the lesion masks.
        Energy-based pointing game measures the fraction of heatmap energy inside the lesion.
        IoU compares the thresholded map (0.5) with the mask.</p>
      {rows.every((row) => row.centre_iou > row.iou) &&
        <p className="research-finding">The centered Gaussian has higher IoU than Grad-CAM for all three classes.</p>}
      <ResultsTable title="Localization by class"
        columns={['Class', 'Images', 'Energy-based pointing game', 'Thresholded IoU',
          'Centered Gaussian energy', 'Centered Gaussian IoU']}
        rows={rows.map((row) => [
          classes[row.classId], row.n, decimal(row.energy), decimal(row.iou),
          decimal(row.centre_energy), decimal(row.centre_iou),
        ])}
      />
    </>
  )
}

function Faithfulness({ rows }) {
  const sk = rows.find(({ classId }) => classId === 'SK')
  return (
    <>
      {sk.deletion_auc > sk.deletion_random_auc &&
        <p className="research-finding">SK deletion AUC is worse than random ordering.</p>}
      <ResultsTable title="Faithfulness AUC by class"
        columns={['Class', 'Images', 'Deletion AUC', 'Random deletion AUC', 'Insertion AUC', 'Random insertion AUC']}
        rows={rows.map((row) => [
          classes[row.classId], row.n, decimal(row.deletion_auc), decimal(row.deletion_random_auc),
          decimal(row.insertion_auc), decimal(row.insertion_random_auc),
        ])}
      />
    </>
  )
}

function CurveChart({ classId, rows }) {
  return (
    <figure>
      <figcaption>{classes[classId]}</figcaption>
      <svg viewBox="0 0 360 228" role="img" aria-label={`Curves for ${classes[classId]}`}>
        {[0, 0.5, 1].map((tick) => (
          <g key={tick}>
            <line className="curve-grid" x1="54" x2="334" y1={182 - tick * 160} y2={182 - tick * 160} />
            <text x="45" y={186 - tick * 160} textAnchor="end">{tick}</text>
            <text x={54 + tick * 280} y="199" textAnchor="middle">{percent(tick).replace('.00', '')}</text>
          </g>
        ))}
        <path className="curve-axis" d="M54 22V182H334" />
        <text x="194" y="221" textAnchor="middle">Fraction of pixels perturbed</text>
        <text x="14" y="102" textAnchor="middle" transform="rotate(-90 14 102)">Mean target score</text>
        {Object.entries(curveStyles).map(([curve, [label, color, dash]]) => (
          <polyline key={curve} aria-label={label} fill="none" stroke={color} strokeWidth="2"
            strokeDasharray={dash}
            points={rows.filter((row) => row.curve === curve)
              .map(({ fraction, p }) => `${54 + fraction * 280},${182 - p * 160}`).join(' ')}
          />
        ))}
      </svg>
    </figure>
  )
}

function Curves({ rows }) {
  return (
    <>
      <ul className="curve-legend" aria-label="Curve legend">
        {Object.entries(curveStyles).map(([curve, [label, color, dash]]) => (
          <li key={curve}>
            <span aria-hidden="true" style={{ borderTopColor: color, borderTopStyle: dash ? 'dashed' : 'solid' }} />
            {label}
          </li>
        ))}
      </ul>
      <div className="curve-charts">
        {Object.keys(classes).map((classId) => (
          <CurveChart key={classId} classId={classId} rows={rows.filter((row) => row.classId === classId)} />
        ))}
      </div>
    </>
  )
}

function Sanity({ rows }) {
  return (
    <>
      <p>Cumulative layer randomization tests sensitivity to learned model weights.
        Spearman rank correlation and structural similarity (SSIM) compare each stage’s
        maps with the trained-model maps. Empty-map fraction reports how often the
        stage yielded an empty map.</p>
      <ResultsTable title="Cascading model randomization by class"
        columns={['Class and stage', 'Images', 'Spearman rank correlation', 'SSIM', 'Empty-map fraction']}
        rows={rows.map((row) => [
          <span key={`${row.classId}-${row.block}`}>{classes[row.classId]} · <span>{row.block}</span></span>,
          row.n, decimal(row.spearman), decimal(row.ssim), percent(row.empty),
        ])}
      />
    </>
  )
}

export function ResearchDashboard() {
  const [attempt, setAttempt] = useState(0)
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const controller = new AbortController()
    async function load() {
      try {
        const result = verifyResearch(await apiJson('/api/research', { signal: controller.signal }))
        if (!controller.signal.aborted) setData(result)
      } catch (failure) {
        if (!controller.signal.aborted) setError(failure.message)
      } finally {
        if (!controller.signal.aborted) setLoading(false)
      }
    }
    load()
    return () => controller.abort()
  }, [attempt])

  const partial = data && ['classification', 'localization', 'faithfulness', 'curves', 'sanity']
    .some((key) => data[key].status === 'error')

  function retry() {
    setLoading(true)
    setError(null)
    setAttempt((previous) => previous + 1)
  }

  return (
    <main className="research-dashboard" id="main-content" tabIndex={-1}>
      <h1>Historical Run 3 results</h1>
      <p>Five-fold cross-validation of ResNet-50 on pooled ISIC 2017 images. Explanation results use
        held-out predictions and are summarized by ground-truth class.</p>
      <p>These historical results describe the original Run 3 experiment. They are separate from
        the reproduced checkpoint used for live analysis. These academic measurements characterize
        model behavior and cannot establish clinical validity.</p>
      <details>
        <summary>Sources and methodology</summary>
        <p>Classification means and standard deviations summarize scores across five test folds.
          Explanation metrics summarize results over held-out images grouped by ground-truth class.
          The labels in <code>results/run3/splits.csv</code> establish the expected image counts
          for each explanation summary (521 MEL, 386 SK and 1,843 NV).</p>
        <ul>
          <li>Classification <code>results/run3/summary.csv</code> and <code>results/run3/config.json</code></li>
          <li>Localization <code>results/gradcam_run3/summary_localisation.csv</code></li>
          <li>Faithfulness <code>results/gradcam_run3/summary_faithfulness.csv</code> and <code>results/gradcam_run3/curves_mean.csv</code></li>
          <li>Randomization <code>results/gradcam_run3/summary_sanity.csv</code></li>
          <li>Explanation settings <code>results/gradcam_run3/config.json</code></li>
        </ul>
      </details>
      {loading && <p role="status">Loading research results…</p>}
      {error && <p role="alert">{error}</p>}
      {error && data && <p>Showing previously loaded results. The latest request failed.</p>}
      {(error || partial) && <button onClick={retry} disabled={loading}>Retry</button>}
      {data && <>
        <section aria-labelledby="research-classification">
          <h2 id="research-classification">Classification performance</h2>
          <SectionResult data={data.classification}>{(rows) => <Classification rows={rows} />}</SectionResult>
        </section>
        <section aria-labelledby="research-localization">
          <h2 id="research-localization">Localization evaluation</h2>
          <SectionResult data={data.localization}>{(rows) => <Localization rows={rows} />}</SectionResult>
        </section>
        <section aria-labelledby="research-faithfulness">
          <h2 id="research-faithfulness">Faithfulness evaluation</h2>
          <p>Lower deletion AUC and higher insertion AUC favor the Grad-CAM attribution ordering.
            The random-order curves provide a reference for both perturbations.</p>
          <SectionResult data={data.faithfulness}>{(rows) => <Faithfulness rows={rows} />}</SectionResult>
          <SectionResult data={data.curves}>{(rows) => <Curves rows={rows} />}</SectionResult>
        </section>
        <section aria-labelledby="research-sanity">
          <h2 id="research-sanity">Model randomization sanity checks</h2>
          <SectionResult data={data.sanity}>{(rows) => <Sanity rows={rows} />}</SectionResult>
        </section>
      </>}
    </main>
  )
}
