import { useEffect, useRef, useState } from 'react'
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
const stages = ['fc', 'layer4', 'layer3', 'layer2', 'layer1', 'conv1']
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
      classIds.includes(row.classId) && stages.includes(row.block)),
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

function ResearchDetail({ title, children }) {
  return <details className="research-detail"><summary>{title}</summary><div>{children}</div></details>
}

function Overview({ data }) {
  const mean = data?.classification.rows?.find(({ row }) => row === 'mean')
  const localization = data?.localization.rows
  const sk = data?.faithfulness.rows?.find(({ classId }) => classId === 'SK')
  return (
    <section className="research-overview" aria-labelledby="research-title">
      <p className="research-eyebrow">Research overview</p>
      <h1 id="research-title">Historical Run 3 results</h1>
      <p>Five-fold cross-validation of ResNet-50 on pooled ISIC 2017 images. Each outer fold
        was evaluated on held-out images. Explanation results use held-out predictions and
        are summarized by ground-truth class.</p>
      <p>The historical experiment is separate from the reproduced checkpoint used for live analysis.
        These academic measurements characterize model behavior and cannot establish clinical validity.
        The study covers three dermoscopic lesion classes and uses dataset masks and reference
        methods to evaluate attribution. Heatmaps do not establish diagnostic correctness.</p>
      {mean && <dl className="research-means">
        <div><dt>Mean macro AUC</dt><dd>{decimal(mean.macro_auc)}</dd></div>
        <div><dt>Mean accuracy</dt><dd>{percent(mean.accuracy)}</dd></div>
        <div><dt>Mean balanced accuracy</dt><dd>{percent(mean.balanced_accuracy)}</dd></div>
      </dl>}
      {data && <div className="research-findings">
        <p><strong>Key comparisons</strong></p>
        <ul>
          {localization?.every((row) => row.centre_iou > row.iou) &&
            <li>The centered Gaussian has higher IoU than Grad-CAM for all three classes.</li>}
          {sk && sk.deletion_auc > sk.deletion_random_auc &&
            <li>SK deletion AUC is worse than random ordering.</li>}
          {!localization && <li>The localization comparison is unavailable in the loaded results.</li>}
          {!sk && <li>The SK deletion comparison is unavailable in the loaded results.</li>}
        </ul>
      </div>}
    </section>
  )
}

function ClassSummaries({ rows, values }) {
  return (
    <div className="research-class-summaries">
      {rows.map((row) => (
        <div className="research-class-card" key={row.classId}>
          <h3>{classes[row.classId]}</h3>
          <dl>{values(row).map(([label, value]) => (
            <div key={label}><dt>{label}</dt><dd>{value}</dd></div>
          ))}</dl>
        </div>
      ))}
    </div>
  )
}

function Classification({ rows }) {
  const mean = rows.find(({ row }) => row === 'mean')
  const classColumns = Object.values(classes).flatMap((name) => [`${name} AUC`, `${name} recall`])
  return (
    <>
      <p>Area under the ROC curve (AUC) measures how well scores rank images of a class above other images.
        Macro AUC gives each class equal weight on a 0–1 scale. Accuracy is the percentage of correct
        predictions. Recall is the percentage of images correctly identified within a class.
        Balanced accuracy averages recall across classes. Higher values indicate better performance.</p>
      <ClassSummaries rows={mean.byClass} values={({ auc, recall }) => [
        ['Mean AUC', decimal(auc)], ['Mean recall', percent(recall)],
      ]} />
      <ResearchDetail title="Fold-level classification results">
        <ResultsTable
          title="Classification performance by fold"
          columns={['Fold', 'Macro AUC', 'Accuracy', 'Balanced accuracy', ...classColumns]}
          rows={rows.map((row) => [
            { mean: 'Fold mean', std: 'Standard deviation' }[row.row] ?? `Fold ${row.row}`,
            decimal(row.macro_auc), percent(row.accuracy), percent(row.balanced_accuracy),
            ...row.byClass.flatMap(({ auc, recall }) => [decimal(auc), percent(recall)]),
          ])}
        />
      </ResearchDetail>
    </>
  )
}

function Localization({ rows }) {
  return (
    <>
      <p>Higher values indicate greater localization agreement with the lesion masks on a 0–1 scale.
        Energy-based pointing game measures the fraction of heatmap energy inside the lesion.
        Intersection over union (IoU) measures overlap between the map thresholded at 0.5 and the mask.
        The centered Gaussian reference places emphasis near the image center.</p>
      <ClassSummaries rows={rows} values={(row) => [
        ['Images', row.n], ['Grad-CAM energy', decimal(row.energy)], ['Grad-CAM IoU', decimal(row.iou)],
        ['Centered Gaussian energy', decimal(row.centre_energy)], ['Centered Gaussian IoU', decimal(row.centre_iou)],
      ]} />
      <ResearchDetail title="Localization data by class">
        <ResultsTable
          title="Localization by class"
          columns={['Class', 'Images', 'Energy-based pointing game', 'Thresholded IoU',
            'Centered Gaussian energy', 'Centered Gaussian IoU']}
          rows={rows.map((row) => [
            classes[row.classId], row.n, decimal(row.energy), decimal(row.iou),
            decimal(row.centre_energy), decimal(row.centre_iou),
          ])}
        />
      </ResearchDetail>
    </>
  )
}

function Faithfulness({ rows }) {
  return (
    <>
      <ClassSummaries rows={rows} values={(row) => [
        ['Images', row.n], ['Deletion AUC', decimal(row.deletion_auc)],
        ['Random deletion AUC', decimal(row.deletion_random_auc)],
        ['Insertion AUC', decimal(row.insertion_auc)], ['Random insertion AUC', decimal(row.insertion_random_auc)],
      ]} />
      <ResearchDetail title="Faithfulness AUC details">
        <ResultsTable
          title="Faithfulness AUC by class"
          columns={['Class', 'Images', 'Deletion AUC', 'Random deletion AUC', 'Insertion AUC', 'Random insertion AUC']}
          rows={rows.map((row) => [
            classes[row.classId], row.n, decimal(row.deletion_auc), decimal(row.deletion_random_auc),
            decimal(row.insertion_auc), decimal(row.insertion_random_auc),
          ])}
        />
      </ResearchDetail>
    </>
  )
}

function CurveChart({ classId, rows }) {
  const description = `curve-description-${classId}`
  return (
    <figure>
      <figcaption>{classes[classId]}</figcaption>
      <svg viewBox="0 0 360 228" role="img" aria-label={`Curves for ${classes[classId]}`} aria-describedby={description}>
        <desc id={description}>Fraction of pixels perturbed versus mean target score.
          Grad-CAM deletion and insertion are compared with random ordering.
          Exact values are in Faithfulness curve data by class.</desc>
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
        {Object.entries(curveStyles).map(([curve, [, color, dash]]) => (
          <polyline key={curve} data-series={curve} fill="none" stroke={color} strokeWidth="2"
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
  const classRows = classIds.map((classId) => [classId, rows.filter((row) => row.classId === classId)])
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
        {classRows.map(([classId, points]) => (
          <CurveChart key={classId} classId={classId} rows={points} />
        ))}
      </div>
      <ResearchDetail title="Faithfulness curve data by class">
        <p>Fractions and mean target scores are on a 0–1 scale. The source is
          {' '}<code>results/gradcam_run3/curves_mean.csv</code>.</p>
        {classRows.map(([classId, points]) => <CurveTable key={classId} classId={classId} rows={points} />)}
      </ResearchDetail>
    </>
  )
}

function CurveTable({ classId, rows }) {
  const byFraction = new Map()
  for (const { fraction, curve, p } of rows) {
    if (!byFraction.has(fraction)) byFraction.set(fraction, {})
    byFraction.get(fraction)[curve] = p
  }
  const series = Object.entries(curveStyles)
  return <ResultsTable title={`Faithfulness curve values for ${classes[classId]}`}
    columns={['Fraction of pixels perturbed', ...series.map(([, [label]]) => label)]}
    rows={Array.from(byFraction, ([fraction, scores]) => [
      String(fraction), ...series.map(([curve]) => scores[curve] ?? 'Unavailable'),
    ])}
  />
}

function Sanity({ rows }) {
  return (
    <>
      <p>Cumulative layer randomization tests sensitivity to learned model weights.
        Spearman rank correlation (−1 to 1) compares the ordering of map values with the
        trained model. Structural similarity (SSIM) compares spatial structure, with 1
        denoting identical inputs. Empty-map fraction is the percentage of images with
        no positive attribution at that stage. Falling similarity can indicate sensitivity
        to weight randomization. Empty maps help contextualize those comparisons.</p>
      <ResultsTable title="Spearman rank correlation by randomization stage (−1 to 1)"
        columns={['Stage', ...classIds]}
        rows={stages.map((stage) => [stage, ...classIds.map((classId) => {
          const match = rows.find((row) => row.block === stage && row.classId === classId)
          return match ? decimal(match.spearman) : 'Unavailable'
        })])}
      />
      <ResearchDetail title="Randomization results by class and stage">
        <ResultsTable
          title="Cascading model randomization by class"
          columns={['Class and stage', 'Images', 'Spearman rank correlation', 'SSIM', 'Empty-map fraction']}
          rows={rows.map((row) => [
            <span key={`${row.classId}-${row.block}`}>{classes[row.classId]} · <span>{row.block}</span></span>,
            row.n, decimal(row.spearman), decimal(row.ssim), percent(row.empty),
          ])}
        />
      </ResearchDetail>
    </>
  )
}

export function ResearchDashboard() {
  const [attempt, setAttempt] = useState(0)
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(true)
  const generation = useRef(0)

  useEffect(() => {
    const controller = new AbortController()
    const current = ++generation.current
    const active = () => generation.current === current && !controller.signal.aborted
    async function load() {
      try {
        const result = await apiJson('/api/research', { signal: controller.signal })
        if (active()) setData(verifyResearch(result))
      } catch (failure) {
        if (active()) setError(failure.message)
      } finally {
        if (active()) setLoading(false)
      }
    }
    load()
    return () => {
      generation.current += 1
      controller.abort()
    }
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
      <Overview data={data} />
      {loading && <p className="research-status" role="status">Loading research results…</p>}
      {error && <p role="alert">{error}</p>}
      {error && data && <p>Showing previously loaded results. The latest request failed.</p>}
      {loading && data && <p>Showing previously loaded results while checking the sources.</p>}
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
            Deletion removes image information in order of attribution and insertion restores it.
            The curves show mean target score on a 0–1 scale as the fraction of perturbed pixels
            increases. AUC summarizes the area under each curve. The random-order curves provide
            a reference for both perturbations.</p>
          <SectionResult data={data.faithfulness}>{(rows) => <Faithfulness rows={rows} />}</SectionResult>
          <SectionResult data={data.curves}>{(rows) => <Curves rows={rows} />}</SectionResult>
        </section>
        <section aria-labelledby="research-sanity">
          <h2 id="research-sanity">Cascading model-randomization sanity checks</h2>
          <SectionResult data={data.sanity}>{(rows) => <Sanity rows={rows} />}</SectionResult>
        </section>
      </>}
      <ResearchDetail title="Sources and methodology">
        <p>Classification means and standard deviations summarize scores across five test folds.
          Explanation metrics summarize results over held-out images grouped by ground-truth class.
          The labels in <code>results/run3/splits.csv</code> establish the expected image counts
          for each explanation summary (521 MEL, 386 SK and 1,843 NV).</p>
        <p>Run 3 used ResNet-50, the Grad-CAM layer4 target, a 0.5 map threshold for the displayed
          IoU, and 100 perturbation intervals for deletion and insertion. Localization compares
          Grad-CAM with a centered Gaussian reference. Faithfulness compares attribution ordering
          with random ordering. Sanity checks randomize model weights cumulatively from the
          classification head toward the input.</p>
        <ul>
          <li>Classification <code>results/run3/summary.csv</code> and <code>results/run3/config.json</code></li>
          <li>Localization <code>results/gradcam_run3/summary_localisation.csv</code></li>
          <li>Faithfulness <code>results/gradcam_run3/summary_faithfulness.csv</code> and <code>results/gradcam_run3/curves_mean.csv</code></li>
          <li>Randomization <code>results/gradcam_run3/summary_sanity.csv</code></li>
          <li>Explanation settings <code>results/gradcam_run3/config.json</code></li>
        </ul>
      </ResearchDetail>
    </main>
  )
}
