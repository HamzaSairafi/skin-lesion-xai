import { useEffect, useId, useRef, useState } from 'react'

const signature = [137, 80, 78, 71, 13, 10, 26, 10]
const wideComparison = '(min-width: 64rem)'
const views = ['Original', 'Grad-CAM', 'Overlay']

export async function decodeExplanation(explanation, target, image) {
  if (explanation?.target !== target) throw new Error('The explanation target did not match the request.')
  if (explanation.status === 'empty' && Object.keys(explanation).length === 2) return explanation
  if (explanation.status === 'error' && Object.keys(explanation).length === 3
      && explanation.error?.code === 'explanation_failed' && typeof explanation.error.message === 'string') {
    return { status: 'error', target, message: explanation.error.message }
  }
  try {
    if (explanation.status !== 'ok' || Object.keys(explanation).length !== 5
        || explanation.width !== image.width || explanation.height !== image.height
        || typeof explanation.pngBase64 !== 'string') throw new Error()
    const bytes = Uint8Array.from(atob(explanation.pngBase64), value => value.charCodeAt(0))
    const view = new DataView(bytes.buffer)
    if (!signature.every((value, index) => bytes[index] === value)
        || view.getUint32(8) !== 13 || view.getUint32(12) !== 0x49484452
        || view.getUint32(16) !== image.width || view.getUint32(20) !== image.height) throw new Error()
    const blob = new Blob([bytes], { type: 'image/png' })
    const bitmap = await createImageBitmap(blob)
    try {
      if (bitmap.width !== image.width || bitmap.height !== image.height) throw new Error()
      return { status: 'ok', target, blob }
    } finally {
      bitmap.close()
    }
  } catch {
    throw new Error('The attribution image could not be decoded at the original image dimensions.')
  }
}

export function Explanation({ image, value, classes, locked, onTarget, onMapError }) {
  const [opacity, setOpacity] = useState(55)
  const [view, setView] = useState('Original')
  const [wide, setWide] = useState(() => window.matchMedia?.(wideComparison).matches ?? true)
  const groupName = useId()
  const heading = useRef(null)
  const targets = useRef(null)
  const viewsGroup = useRef(null)
  const opacityControl = useRef(null)
  const target = value.target
  const ready = value.status === 'ok'
  const showOpacity = ready && (wide || view === 'Overlay')
  const size = { width: image.width, height: image.height }

  function focusTarget() {
    const selected = targets.current?.querySelector('[aria-pressed="true"]:not(:disabled)')
    const destination = selected ?? heading.current
    destination?.focus()
  }

  useEffect(() => {
    const media = window.matchMedia?.(wideComparison)
    if (!media) return
    function resize() {
      const focused = document.activeElement
      const selectedView = viewsGroup.current?.querySelector('input:checked')?.value
      if (media.matches ? viewsGroup.current?.contains(focused)
        : opacityControl.current?.contains(focused) && selectedView !== 'Overlay') {
        focusTarget()
      }
      setWide(media.matches)
    }
    media.addEventListener('change', resize)
    return () => media.removeEventListener('change', resize)
  }, [])

  function reportMapError() {
    if (opacityControl.current?.contains(document.activeElement)) focusTarget()
    onMapError(value)
  }

  return (
    <section className="analysis-panel explanation" aria-labelledby="explanation-heading">
      <h2 id="explanation-heading" ref={heading} tabIndex={-1}>Grad-CAM explanation</h2>
      <p>Grad-CAM highlights regions with positive attribution to the selected model score.
        The map is not a segmentation mask and does not establish diagnostic correctness or clinical validity.</p>
      <div className="explanation-controls">
        <fieldset ref={targets} disabled={locked}>
          <legend>Explanation target</legend>
          <div className="explanation-options">
            {Object.keys(classes).map(id => <button key={id} type="button" disabled={locked} aria-pressed={id === target}
              onClick={() => onTarget(id)}>{id}</button>)}
          </div>
        </fieldset>
        <fieldset ref={viewsGroup} hidden={wide}>
          <legend>Comparison view</legend>
          <div className="explanation-options">
            {views.map(option => <label key={option} className="explanation-view">
              <input type="radio" name={groupName} value={option} checked={view === option}
                onChange={() => setView(option)} />
              {option}
            </label>)}
          </div>
        </fieldset>
        <div className="explanation-opacity" ref={opacityControl} hidden={!showOpacity}>
          <label htmlFor={`${groupName}-opacity`}>Overlay opacity</label>
          <span aria-hidden="true">{opacity}%</span>
          <input id={`${groupName}-opacity`} type="range" min="0" max="100" value={opacity}
            aria-valuetext={`${opacity}%`} disabled={!showOpacity || locked}
            onChange={event => setOpacity(Number(event.target.value))} />
        </div>
      </div>
      <p className="explanation-target">Current target <strong>{classes[target]}</strong></p>
      {value.status === 'loading' && <p role="status">Computing the selected explanation…</p>}
      {value.status === 'empty' && <p role="status">No positive attribution for this target.</p>}
      {value.status === 'error' && <>
        <p role="alert">{value.message}</p>
        <button type="button" disabled={locked} onClick={() => {
          focusTarget()
          onTarget(target, true)
        }}>Retry explanation</button>
      </>}
      <div className="explanation-images">
        <figure hidden={!wide && view !== 'Original'}>
          <figcaption>Original</figcaption>
          <img src={image.url} alt="Original image" {...size} />
        </figure>
        <figure hidden={!wide && view !== 'Grad-CAM'}>
          <figcaption>Grad-CAM</figcaption>
          {ready
            ? <img src={value.url} alt="Grad-CAM attribution map" onError={reportMapError} {...size} />
            : <p className="explanation-placeholder">No map to display.</p>}
        </figure>
        <figure hidden={!wide && view !== 'Overlay'}>
          <figcaption>Aligned overlay</figcaption>
          <div className="explanation-overlay">
            <img src={image.url} alt="Original image beneath the overlay" {...size} />
            {ready && <img className="explanation-layer" src={value.url} alt="Grad-CAM overlay"
              onError={reportMapError} style={{ opacity: opacity / 100 }} {...size} />}
          </div>
          {!ready && <p className="explanation-placeholder">Original image only. No attribution layer.</p>}
        </figure>
      </div>
    </section>
  )
}
