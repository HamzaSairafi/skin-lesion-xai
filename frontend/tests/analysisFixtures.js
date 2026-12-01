import { createHash, webcrypto } from 'node:crypto'
import { vi } from 'vitest'

export const LIMITS = { maxBytes: 1024, maxWidth: 8, maxHeight: 8, maxPixels: 48 }
export const MODEL = {
  modelId: 'a'.repeat(64), label: 'Controlled Run 3', runId: 'run', fold: 3, epoch: 23,
  validationMacroAuc: 0.9, architecture: 'resnet50', classes: ['MEL', 'SK', 'NV'], device: 'cpu',
}

export function png(width = 8, height = 6, chunks = []) {
  const raster = new Uint8Array(13)
  const header = new DataView(raster.buffer)
  header.setUint32(0, width)
  header.setUint32(4, height)
  raster[8] = 8
  raster[9] = 2
  const chunk = (type, data) => [
    ...uint32(data.length), ...Array.from(type, c => c.charCodeAt(0)), ...data, 0, 0, 0, 0,
  ]
  return Uint8Array.from([137, 80, 78, 71, 13, 10, 26, 10,
    ...chunk('IHDR', raster), ...chunks.flatMap(([name, payload]) => chunk(name, payload)),
    ...chunk('IDAT', [0]), ...chunk('IEND', [])])
}

function uint32(n) {
  return [n >>> 24, (n >>> 16) & 255, (n >>> 8) & 255, n & 255]
}

export function response(body, status = 200, allow = '') {
  return { ok: status < 300, status, headers: { get: () => allow }, json: async () => body }
}

export function backend({ model = { status: 'ready', model: MODEL }, limits = LIMITS,
  available = true, analyze = () => response(result()) } = {}) {
  const fetch = vi.fn(async (path, options = {}) => {
    if (path === '/api/health') return response({ status: 'ok', uploadLimits: limits })
    if (path === '/api/model') return response(model)
    if (options.method === 'OPTIONS') return response(null, available ? 200 : 404, 'POST, OPTIONS')
    if (path === '/api/analyze') return analyze(options)
    throw new Error(`Unexpected path ${path}`)
  })
  vi.stubGlobal('fetch', fetch)
  return fetch
}

export function file(bytes = png(), name = 'private-name.png') {
  return new File([bytes], name, { type: 'application/octet-stream' })
}

export function result(overrides = {}) {
  return { model: MODEL, imageId: createHash('sha256').update(png()).digest('hex'),
    classification: { predictedClass: 'SK', scores: [
      { classId: 'MEL', score: 0.2 }, { classId: 'SK', score: 0.6 }, { classId: 'NV', score: 0.2 },
    ] }, explanation: { status: 'empty', target: 'SK' }, ...overrides }
}

export function browserMocks() {
  if (!Blob.prototype.arrayBuffer) {
    Object.defineProperty(Blob.prototype, 'arrayBuffer', { value() {
      return new Promise((resolve, reject) => {
        const reader = new FileReader()
        reader.onload = () => resolve(reader.result)
        reader.onerror = reject
        reader.readAsArrayBuffer(this)
      })
    } })
  }
  vi.stubGlobal('crypto', webcrypto)
  URL.createObjectURL = vi.fn(() => 'blob:controlled-preview')
  URL.revokeObjectURL = vi.fn()
}
