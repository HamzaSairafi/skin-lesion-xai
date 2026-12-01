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

export function Gallery({ classes, revision, locked, choice, onChoose }) {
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
    <p>Dataset labels come from ISIC 2017. The relationship describes membership for the active model.</p>
    {state.loading && <p role="status">Loading the research gallery…</p>}
    {state.error && <>
      <p role="status">{state.error}</p>
      <button type="button" disabled={locked} onClick={() => retryList(value => value + 1)}>Retry gallery</button>
    </>}
    {choice?.loading && <p role="status">Loading {choice.example.sourceId}…</p>}
    {choice?.error && <div>
      <p role="status">{choice.error}</p>
      <button type="button" disabled={locked} onClick={() => onChoose(choice.example)}>Retry sample</button>
    </div>}
    {state.examples && <div className="gallery-groups">
      {Object.entries(classes).map(([label, name]) => <section key={label}>
        <h3>{name}</h3>
        <ul>{state.examples.filter(row => row.label === label).map(row => <li key={row.id}>
          <img src={row.imageUrl} alt={`Dermoscopic sample ${row.sourceId}`} loading="lazy" />
          <p>{row.source} · {row.sourceId}</p>
          <p>Dataset label · {name}</p>
          <p>{row.permission}</p>
          <p>Outer fold {row.fold} · {relationships[row.relationship]}</p>
          <button type="button" disabled={locked} onClick={() => onChoose(row)}>Select {row.sourceId}</button>
        </li>)}</ul>
      </section>)}
    </div>}
  </section>
}
