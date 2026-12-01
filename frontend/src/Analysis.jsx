import { useEffect, useRef, useState } from 'react'
import { apiJson, canAnalyze } from './api.js'
import { preparePreview } from './preview.js'
import './analysis.css'

const classes = { MEL: 'Melanoma (MEL)', SK: 'Seborrheic keratosis (SK)', NV: 'Benign nevus (NV)' }
const order = Object.keys(classes)
const limitKeys = ['maxBytes', 'maxWidth', 'maxHeight', 'maxPixels']
const digestPattern = /^[a-f0-9]{64}$/

function isModel(model) {
  return exactKeys(model, ['modelId', 'label', 'architecture', 'runId', 'fold', 'epoch', 'validationMacroAuc', 'classes', 'device'])
    && typeof model.modelId === 'string' && digestPattern.test(model.modelId)
    && ['label', 'architecture', 'runId'].every(key => typeof model[key] === 'string' && model[key])
    && [null, 0, 1, 2, 3, 4].includes(model.fold)
    && (model.epoch === null || Number.isInteger(model.epoch) && model.epoch >= 0)
    && (model.validationMacroAuc === null || validScore(model.validationMacroAuc))
    && ['cpu', 'cuda'].includes(model.device) && Array.isArray(model.classes)
    && model.classes.length === order.length && order.every((id, index) => model.classes[index] === id)
}

function validScore(value) {
  return Number.isFinite(value) && value >= 0 && value <= 1
}

function exactKeys(value, keys) {
  return value && Object.keys(value).length === keys.length && keys.every(key => Object.hasOwn(value, key))
}

function classificationFrom(result, model, imageId, image) {
  const classification = result?.classification
  const scores = classification?.scores
  const explanation = result?.explanation
  if (!exactKeys(result, ['model', 'imageId', 'classification', 'explanation'])
      || !isModel(result.model) || result.model.modelId !== model.modelId || result.imageId !== imageId
      || !exactKeys(classification, ['predictedClass', 'scores']) || !Array.isArray(scores)
      || scores.length !== order.length || !order.every((id, index) =>
        exactKeys(scores[index], ['classId', 'score']) && scores[index].classId === id && validScore(scores[index].score))) {
    throw new Error('The backend returned an invalid or mismatched analysis result.')
  }
  const predicted = scores.reduce((best, row) => row.score > best.score ? row : best)
  const behavior = explanation?.status
  if (classification.predictedClass !== predicted.classId || explanation?.target !== predicted.classId
      || !(behavior === 'empty' && exactKeys(explanation, ['status', 'target'])
        || behavior === 'error' && exactKeys(explanation, ['status', 'target', 'error'])
        && explanation.error?.code === 'explanation_failed' && typeof explanation.error.message === 'string'
        || behavior === 'ok' && exactKeys(explanation, ['status', 'target', 'width', 'height', 'pngBase64'])
        && explanation.width === image.width && explanation.height === image.height
        && typeof explanation.pngBase64 === 'string' && explanation.pngBase64)) {
    throw new Error('The backend returned an inconsistent analysis result.')
  }
  return classification
}

export function Analysis() {
  const [revision, refresh] = useState(0)
  const [connection, setConnection] = useState({ checking: true })
  const [selection, setSelection] = useState(null)
  const [result, setResult] = useState(null)
  const [error, setError] = useState(null)
  const [previewing, setPreviewing] = useState(false)
  const [processing, setProcessing] = useState(false)
  const generation = useRef(0)
  const objectUrl = useRef(null)
  const submission = useRef(null)

  function releasePreview() {
    if (objectUrl.current) URL.revokeObjectURL(objectUrl.current)
    objectUrl.current = null
  }

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    Promise.all([apiJson('/api/health', { signal }), apiJson('/api/model', { signal }), canAnalyze(signal)])
      .then(([health, status, available]) => {
        if (signal.aborted) return
        const limits = health?.uploadLimits
        if (health?.status !== 'ok' || !(limits === null || limitKeys.every(key =>
          Number.isSafeInteger(limits?.[key]) && limits[key] > 0))) {
          throw new Error('The backend returned invalid upload limits.')
        }
        if (!(status?.status === 'ready' && isModel(status.model)
            || status?.status === 'unavailable' && typeof status.error?.message === 'string')) {
          throw new Error('The backend returned invalid model status.')
        }
        setConnection({ limits, model: status.model, unavailable: status.error?.message, available })
      })
      .catch(error => {
        if (!signal.aborted) setConnection({ error: error.message })
      })
    return () => controller.abort()
  }, [revision])

  useEffect(() => () => {
    generation.current += 1
    submission.current?.abort()
    releasePreview()
  }, [])

  async function selectImage(event) {
    if (submission.current || !connection.limits) return
    const file = event.target.files[0]
    event.target.value = ''
    const current = ++generation.current
    releasePreview()
    setSelection(null)
    setResult(null)
    setError(null)
    setPreviewing(Boolean(file))
    if (!file) return
    try {
      const { blob, ...metadata } = await preparePreview(file, connection.limits)
      if (generation.current !== current) return
      objectUrl.current = URL.createObjectURL(blob)
      setSelection({ ...metadata, file, url: objectUrl.current })
    } catch (error) {
      if (generation.current === current) setError({ message: error.message })
    } finally {
      if (generation.current === current) setPreviewing(false)
    }
  }

  function previewFailed(current) {
    if (objectUrl.current !== current.url) return
    generation.current += 1
    submission.current?.abort()
    submission.current = null
    setProcessing(false)
    releasePreview()
    setSelection(null)
    setResult(null)
    setError({ message: 'The browser could not decode this image preview.' })
  }

  async function analyze() {
    if (!selection || !connection.available || !connection.model || !connection.limits || submission.current) return
    const controller = new AbortController()
    submission.current = controller
    const current = generation.current
    const { signal } = controller
    setProcessing(true)
    setError(null)
    setResult(null)
    try {
      const hash = await crypto.subtle.digest('SHA-256', await selection.file.arrayBuffer())
      const imageId = Array.from(new Uint8Array(hash), byte => byte.toString(16).padStart(2, '0')).join('')
      if (signal.aborted) return
      const form = new FormData()
      form.append('image', selection.file.slice(0, selection.file.size, `image/${selection.format}`),
        selection.format === 'jpeg' ? 'image.jpg' : 'image.png')
      const reply = await apiJson('/api/analyze', { form, signal })
      if (!signal.aborted && generation.current === current) {
        setResult(classificationFrom(reply, connection.model, imageId, selection))
      }
    } catch (error) {
      if (!signal.aborted && generation.current === current) setError({ message: error.message, retry: true })
    } finally {
      if (!signal.aborted && submission.current === controller) {
        submission.current = null
        setProcessing(false)
      }
    }
  }

  function reconnect() {
    if (submission.current) return
    generation.current += 1
    releasePreview()
    setSelection(null)
    setResult(null)
    setError(null)
    setPreviewing(false)
    setConnection({ checking: true })
    refresh(value => value + 1)
  }

  const { limits, model } = connection
  const disabled = !selection || processing || !connection.available || !limits || !model
  return (
    <main className="analysis-page">
      <header>
        <h1>Image analysis</h1>
        <p>For academic research. Only dermoscopic images are intended. The output is not a medical diagnosis.</p>
        <p>Supported classes are {order.map(id => classes[id]).join(', ')}. Arbitrary skin conditions are outside its validated scope.</p>
      </header>
      <div className="analysis-grid">
        <section className="analysis-panel" aria-labelledby="selection-heading">
          <h2 id="selection-heading">Select an image</h2>
          <label htmlFor="dermoscopic-file">Dermoscopic image</label>
          <input id="dermoscopic-file" type="file" accept="image/jpeg,image/png"
            onChange={selectImage} disabled={!limits || processing} />
          <p>JPEG or PNG{limits && ` · Up to ${limits.maxBytes.toLocaleString('en-US')} bytes · ${limits.maxWidth} × ${limits.maxHeight} px · ${limits.maxPixels.toLocaleString('en-US')} pixels`}</p>
          {!connection.checking && !connection.error && !limits && <p>Upload limits are unavailable.</p>}
          {previewing && <p role="status">Preparing preview…</p>}
          {selection && <img className="analysis-preview" src={selection.url} key={selection.url}
            alt="Selected image preview" onError={() => previewFailed(selection)} />}
          {error && <p role="alert">{error.message}</p>}
          <button type="button" onClick={analyze} disabled={disabled}>
            {processing ? 'Analyzing…' : error?.retry ? 'Retry analysis' : 'Analyze'}
          </button>
          {processing && <p role="status">Analyzing the selected image…</p>}
        </section>
        <section className="analysis-panel" aria-labelledby="model-heading">
          <h2 id="model-heading">Active model</h2>
          {connection.checking && <p role="status">Checking backend…</p>}
          {connection.error && <p role="alert">{connection.error}</p>}
          {connection.unavailable && <p>{connection.unavailable}</p>}
          {model && <dl>
            <dt>Model</dt><dd>{model.label}</dd>
            <dt>Architecture</dt><dd>{model.architecture}</dd>
            <dt>Device</dt><dd>{model.device.toUpperCase()}</dd>
            {model.fold !== null && <><dt>Fold</dt><dd>{model.fold}</dd></>}
            {model.epoch !== null && <><dt>Epoch</dt><dd>{model.epoch}</dd></>}
            <dt>Model ID</dt><dd><code>{model.modelId}</code></dd>
          </dl>}
          {!connection.checking && !connection.error && !connection.available
            && <p>Analysis submission is unavailable in this build. You can preview images when upload limits are available.</p>}
          <button type="button" onClick={reconnect} disabled={connection.checking || processing}>Check backend</button>
          {result && <section>
            <h2>Classification</h2>
            <p>Predicted class <strong>{classes[result.predictedClass]}</strong></p>
            <table>
              <caption>Model scores</caption>
              <thead><tr><th scope="col">Class</th><th scope="col">Score</th></tr></thead>
              <tbody>{result.scores.map(({ classId, score }) => <tr key={classId}>
                <th scope="row">{classes[classId]}</th><td>{score.toFixed(4)}</td>
              </tr>)}</tbody>
            </table>
          </section>}
        </section>
      </div>
    </main>
  )
}
