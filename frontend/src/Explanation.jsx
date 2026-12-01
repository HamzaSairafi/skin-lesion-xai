import { useState } from 'react'

const signature = [137, 80, 78, 71, 13, 10, 26, 10]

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
  const target = value.target
  const ready = value.status === 'ok'
  const size = { width: image.width, height: image.height }
  return (
    <section className="analysis-panel explanation" aria-labelledby="explanation-heading">
      <h2 id="explanation-heading">Grad-CAM explanation</h2>
      <p>Grad-CAM highlights regions with positive attribution to the selected class score. These highlights do not establish diagnostic correctness or clinical validity.</p>
      <fieldset disabled={locked}>
        <legend>Explanation target</legend>
        {Object.keys(classes).map(id => <button key={id} type="button" disabled={locked} aria-pressed={id === target}
          onClick={() => onTarget(id)}>{id}</button>)}
      </fieldset>
      <p>Current target <strong>{classes[target]}</strong></p>
      {value.status === 'loading' && <p role="status">Computing the selected explanation…</p>}
      {value.status === 'empty' && <p>No positive attribution for this target.</p>}
      {value.status === 'error' && <>
        <p role="alert">{value.message}</p>
        <button type="button" disabled={locked} onClick={() => onTarget(target, true)}>Retry explanation</button>
      </>}
      <label>
        Overlay opacity
        <input type="range" min="0" max="100" value={opacity} disabled={!ready || locked}
          onChange={event => setOpacity(Number(event.target.value))} />
      </label>
      <div className="explanation-images">
        <figure>
          <figcaption>Original</figcaption>
          <img src={image.url} alt="Original image" {...size} />
        </figure>
        {ready && <>
          <figure>
            <figcaption>Grad-CAM for {target}</figcaption>
            <img src={value.url} alt="Grad-CAM attribution map" onError={() => onMapError(value)} {...size} />
          </figure>
          <figure>
            <figcaption>Aligned overlay</figcaption>
            <div className="explanation-overlay">
              <img src={image.url} alt="Original image beneath the overlay" {...size} />
              <img className="explanation-layer" src={value.url} alt="Grad-CAM overlay"
                onError={() => onMapError(value)} style={{ opacity: opacity / 100 }} {...size} />
            </div>
          </figure>
        </>}
      </div>
    </section>
  )
}
