import { useEffect, useState } from 'react'
import { apiJson } from './api.js'

const relationships = {
  held_out_test: 'Held-out test fold',
  training: 'Training set',
  validation: 'Validation set',
  unknown: 'Unverified membership',
}

function validatedExamples(data, classes) {
  const rows = data?.examples
  if (!Array.isArray(rows) || rows.length !== 6 || !rows.every(row =>
    row && /^[A-Za-z0-9_-]{1,80}$/.test(row.id) && typeof row.id === 'string'
    && ['sourceId', 'source', 'permission'].every(key => typeof row[key] === 'string' && row[key].trim())
    && Object.hasOwn(classes, row.label) && Object.hasOwn(relationships, row.relationship)
    && [0, 1, 2, 3, 4].includes(row.fold) && row.imageUrl === `/api/gallery/${row.id}/image`)
    || new Set(rows.map(row => row.id)).size !== 6 || new Set(rows.map(row => row.sourceId)).size !== 6
    || Object.keys(classes).some(label => rows.filter(row => row.label === label).length !== 2)) {
    throw new Error('The backend returned invalid gallery data.')
  }
  return rows
}

export function Gallery({ classes, revision, locked, choice, selectedId, onChoose }) {
  const [retry, retryList] = useState(0)
  const [state, setState] = useState({ loading: true })

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    setState({ loading: true })
    apiJson('/api/gallery', { signal }).then(data => {
      if (!signal.aborted) setState({ examples: validatedExamples(data, classes) })
    }).catch(error => {
      if (!signal.aborted) setState({ error: error.message })
    })
    return () => controller.abort()
  }, [classes, revision, retry])

  return <section className="analysis-panel gallery" aria-labelledby="gallery-heading">
    <h2 id="gallery-heading">Research gallery</h2>
    <p className="gallery-intro">These six ISIC 2017 samples carry dataset labels from reference annotations.
      Model predictions are independent outputs. Membership is relative to the active model.</p>
    <p className="gallery-instruction">Selecting a sample prepares a preview. Choose Analyze to run inference.</p>
    {state.loading && <p role="status">Loading the research gallery…</p>}
    {state.error && <>
      <p role="status">{state.error}</p>
      <button type="button" disabled={locked} onClick={() => retryList(value => value + 1)}>Retry gallery</button>
    </>}
    {state.examples && <div className="gallery-groups">
      {Object.entries(classes).map(([label, name]) => <section key={label} aria-labelledby={`gallery-class-${label}`}>
        <h3 id={`gallery-class-${label}`}>{name}</h3>
        <ul>{state.examples.filter(row => row.label === label).map(row => {
          const pending = choice?.example.id === row.id ? choice : null
          return <li className="gallery-card" key={row.id}>
            <img src={row.imageUrl} alt={`Dermoscopic sample ${row.sourceId}`} loading="lazy" />
            <div className="gallery-card-info">
              <p className="gallery-source-id">{row.sourceId}</p>
              <p><strong>Dataset label</strong> · {name}</p>
              <p><strong>Source</strong> · {row.source}</p>
              <p><strong>Permission</strong> · {row.permission}</p>
              <p>Outer fold {row.fold} · {relationships[row.relationship]}</p>
            </div>
            <div className="gallery-card-actions">
              <button type="button" disabled={locked} onClick={() => onChoose(row)}>Select {row.sourceId}</button>
              {selectedId === row.id && <a href="#selection-heading">Go to image preview</a>}
            </div>
            {pending?.loading && <p className="gallery-sample-status" role="status">Loading {row.sourceId}…</p>}
            {pending?.error && <div className="gallery-sample-status">
              <p role="status">{pending.error}</p>
              <button type="button" disabled={locked} onClick={() => onChoose(row)}>Retry sample</button>
            </div>}
          </li>
        })}</ul>
      </section>)}
    </div>}
  </section>
}
