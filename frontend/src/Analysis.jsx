import { useEffect, useRef, useState } from 'react'
import { apiBlob, apiJson } from './api.js'
import { decodeExplanation, Explanation } from './Explanation.jsx'
import { Gallery } from './Gallery.jsx'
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

function classificationFrom(result, model, imageId) {
  const classification = result?.classification
  const scores = classification?.scores
  if ((isModel(result?.model) && result.model.modelId !== model.modelId)
      || (typeof result?.imageId === 'string' && digestPattern.test(result.imageId) && result.imageId !== imageId)) {
    throw staleIdentity()
  }
  if (!exactKeys(result, ['model', 'imageId', 'classification', 'explanation'])
      || !isModel(result.model) || result.model.modelId !== model.modelId || result.imageId !== imageId
      || !exactKeys(classification, ['predictedClass', 'scores']) || !Array.isArray(scores)
      || scores.length !== order.length || !order.every((id, index) =>
        exactKeys(scores[index], ['classId', 'score']) && scores[index].classId === id && validScore(scores[index].score))) {
    throw new Error('The backend returned an invalid or mismatched analysis result.')
  }
  const predicted = scores.reduce((best, row) => row.score > best.score ? row : best)
  // The backend enforces the frozen FP32 unit-sum tolerance. The wire contract
  // supplies no numerical tolerance for the browser to enforce independently.
  if (classification.predictedClass !== predicted.classId) {
    throw new Error('The backend returned an inconsistent analysis result.')
  }
  return classification
}

function staleIdentity() {
  return Object.assign(new Error('The model or image identity changed. Analyze the image again.'), { status: 409 })
}

function imageForm(selection) {
  const form = new FormData()
  form.append('image', selection.file.slice(0, selection.file.size, `image/${selection.format}`),
    selection.format === 'jpeg' ? 'image.jpg' : 'image.png')
  return form
}

export function Analysis() {
  const [revision, refresh] = useState(0)
  const [connection, setConnection] = useState({ checking: true })
  const [selection, setSelection] = useState(null)
  const [result, setResult] = useState(null)
  const [explanation, setExplanation] = useState(null)
  const [error, setError] = useState(null)
  const [previewing, setPreviewing] = useState(false)
  const [galleryChoice, setGalleryChoice] = useState(null)
  const [processing, setProcessing] = useState(false)
  const generation = useRef(0)
  const objectUrl = useRef(null)
  const mapUrl = useRef(null)
  const submission = useRef(null)
  const galleryRequest = useRef(null)

  function releasePreview() {
    if (objectUrl.current) URL.revokeObjectURL(objectUrl.current)
    objectUrl.current = null
  }

  function releaseMap() {
    if (mapUrl.current) URL.revokeObjectURL(mapUrl.current)
    mapUrl.current = null
  }

  function clearMap() {
    releaseMap()
    setExplanation(null)
  }

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    Promise.all([apiJson('/api/health', { signal }), apiJson('/api/model', { signal })])
      .then(([health, status]) => {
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
        setConnection({ limits, model: status.model, unavailable: status.error?.message })
      })
      .catch(error => {
        if (!signal.aborted) setConnection({ error: error.message })
      })
    return () => controller.abort()
  }, [revision])

  useEffect(() => () => {
    generation.current += 1
    submission.current?.abort()
    galleryRequest.current?.abort()
    releasePreview()
    releaseMap()
  }, [])

  function selectImage(event) {
    if (submission.current || galleryRequest.current || !connection.limits) return
    const file = event.target.files[0]
    event.target.value = ''
    setGalleryChoice(null)
    return select(() => file, null)
  }

  async function select(getFile, example) {
    const current = ++generation.current
    releasePreview()
    clearMap()
    setSelection(null)
    setResult(null)
    setError(null)
    setPreviewing(true)
    try {
      const file = await getFile()
      if (!file || generation.current !== current) return
      const { blob, ...metadata } = await preparePreview(file, connection.limits)
      if (generation.current !== current) return
      objectUrl.current = URL.createObjectURL(blob)
      setSelection({ ...metadata, file, url: objectUrl.current, datasetLabel: example?.label })
    } catch (error) {
      if (generation.current === current) {
        if (example) setGalleryChoice({ example, error: error.message })
        else setError({ message: error.message })
      }
    } finally {
      if (generation.current === current) setPreviewing(false)
    }
  }

  async function chooseGallery(example) {
    if (submission.current || galleryRequest.current || previewing || !connection.limits) return
    const controller = new AbortController()
    galleryRequest.current = controller
    setGalleryChoice({ example, loading: true })
    try {
      await select(() => apiBlob(example.imageUrl, { signal: controller.signal }), example)
    } finally {
      galleryRequest.current = null
      if (!controller.signal.aborted) setGalleryChoice(choice => choice?.error ? choice : null)
    }
  }

  function previewFailed(current) {
    if (objectUrl.current !== current.url) return
    generation.current += 1
    submission.current?.abort()
    submission.current = null
    setProcessing(false)
    releasePreview()
    clearMap()
    setSelection(null)
    setResult(null)
    setError({ message: 'The browser could not decode this image preview.' })
  }

  function refreshStale() {
    clearMap()
    setResult(null)
    setError({ message: staleIdentity().message })
    setConnection({ checking: true })
    refresh(value => value + 1)
  }

  async function storeMap(payload, target, image, active) {
    try {
      const { blob, ...map } = await decodeExplanation(payload, target, image)
      if (!active()) return
      if (blob) mapUrl.current = URL.createObjectURL(blob)
      setExplanation({ ...map, url: mapUrl.current })
    } catch (error) {
      if (active()) setExplanation({ status: 'error', target, message: error.message })
    }
  }

  function mapFailed(value) {
    if (mapUrl.current !== value.url) return
    releaseMap()
    setExplanation({ status: 'error', target: value.target, message: 'The browser could not display the attribution image.' })
  }

  async function submit(mode, operation, failed) {
    if (submission.current) return
    const controller = new AbortController()
    submission.current = controller
    const current = generation.current
    const { signal } = controller
    const active = () => !signal.aborted && generation.current === current
    setProcessing(mode)
    setError(null)
    try {
      await operation(signal, active)
    } catch (error) {
      if (active()) {
        if (error.status === 409) refreshStale()
        else failed(error)
      }
    } finally {
      if (!signal.aborted && submission.current === controller) {
        submission.current = null
        setProcessing(false)
      }
    }
  }

  function analyze() {
    if (!selection || !connection.model || !connection.limits || submission.current || galleryRequest.current) return
    clearMap()
    setResult(null)
    return submit('analysis', async (signal, active) => {
      const hash = await crypto.subtle.digest('SHA-256', await selection.file.arrayBuffer())
      const imageId = Array.from(new Uint8Array(hash), byte => byte.toString(16).padStart(2, '0')).join('')
      if (!active()) return
      const reply = await apiJson('/api/analyze', { form: imageForm(selection), signal })
      if (!active()) return
      const classification = classificationFrom(reply, connection.model, imageId)
      setResult({ ...classification, imageId, modelId: reply.model.modelId })
      const target = classification.predictedClass
      setExplanation({ status: 'loading', target })
      await storeMap(reply.explanation, target, selection, active)
    }, error => setError({ message: error.message, retry: true }))
  }

  function changeTarget(target, retry = false) {
    if (!selection || !result || submission.current || (!retry && target === explanation.target)) return
    releaseMap()
    setExplanation({ status: 'loading', target })
    return submit('explanation', async (signal, active) => {
      const form = imageForm(selection)
      form.append('modelId', result.modelId)
      form.append('imageId', result.imageId)
      form.append('target', target)
      const reply = await apiJson('/api/explain', { form, signal })
      if (!active()) return
      if (!exactKeys(reply, ['modelId', 'imageId', 'explanation'])) {
        throw new Error('The backend returned an invalid explanation result.')
      }
      if (reply.modelId !== result.modelId || reply.imageId !== result.imageId) throw staleIdentity()
      await storeMap(reply.explanation, target, selection, active)
    }, error => setExplanation({ status: 'error', target, message: error.message }))
  }

  function reconnect() {
    if (submission.current || galleryRequest.current) return
    generation.current += 1
    releasePreview()
    clearMap()
    setSelection(null)
    setResult(null)
    setError(null)
    setPreviewing(false)
    setGalleryChoice(null)
    setConnection({ checking: true })
    refresh(value => value + 1)
  }

  const { limits, model } = connection
  const disabled = !selection || processing || !limits || !model
  return (
    <main className="analysis-page" id="main-content" tabIndex={-1}>
      <div className="analysis-intro">
        <h1>Image analysis</h1>
        <p>For academic research. Only dermoscopic images are intended. The output is not a medical diagnosis.</p>
        <p>Supported classes are {order.map(id => classes[id]).join(', ')}. Arbitrary skin conditions are outside its validated scope.</p>
        <p>Model scores are not diagnostic probabilities.</p>
      </div>
      <div className="analysis-grid">
        <section className="analysis-panel" aria-labelledby="selection-heading">
          <h2 id="selection-heading">Select an image</h2>
          <label htmlFor="dermoscopic-file">Dermoscopic image</label>
          <input id="dermoscopic-file" type="file" accept="image/jpeg,image/png"
            onChange={selectImage} disabled={!limits || processing || galleryChoice?.loading} />
          <p>JPEG or PNG{limits && ` · Up to ${limits.maxBytes.toLocaleString('en-US')} bytes · ${limits.maxWidth} × ${limits.maxHeight} px · ${limits.maxPixels.toLocaleString('en-US')} pixels`}</p>
          {!connection.checking && !connection.error && !limits && <p>Upload limits are unavailable.</p>}
          {previewing && <p role="status">Preparing preview…</p>}
          {selection && <img className="analysis-preview" src={selection.url} key={selection.url}
            alt="Selected image preview" onError={() => previewFailed(selection)} />}
          {selection?.datasetLabel && <p>Selected dataset label · {classes[selection.datasetLabel]}</p>}
          {error && <p role="alert">{error.message}</p>}
          <button className="button-primary" type="button" onClick={analyze} disabled={disabled}>
            {processing === 'analysis' ? 'Analyzing…' : error?.retry ? 'Retry analysis' : 'Analyze'}
          </button>
          {processing === 'analysis' && <p role="status">Analyzing the selected image…</p>}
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
          <button type="button" onClick={reconnect} disabled={connection.checking || processing || galleryChoice?.loading}>Check backend</button>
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
      {selection && result && explanation && <Explanation image={selection} value={explanation}
        classes={classes} locked={Boolean(processing)} onTarget={changeTarget} onMapError={mapFailed} />}
      <Gallery classes={classes} revision={revision} locked={Boolean(processing || previewing || !limits)}
        choice={galleryChoice} onChoose={chooseGallery} />
    </main>
  )
}
