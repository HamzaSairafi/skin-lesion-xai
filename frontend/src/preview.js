const pngSignature = [137, 80, 78, 71, 13, 10, 26, 10]

async function header(file, offset, length) {
  if (offset < 0 || offset + length > file.size) throw new Error('The image header is incomplete.')
  return new DataView(await file.slice(offset, offset + length).arrayBuffer())
}

function text(view, start, length) {
  return Array.from({ length }, (_, index) => String.fromCharCode(view.getUint8(start + index))).join('')
}

export function validatePreviewSize(width, height, limits) {
  if (!width || !height) throw new Error('The image dimensions could not be determined.')
  for (const [value, max, name] of [
    [width, limits.maxWidth, 'width'], [height, limits.maxHeight, 'height'],
    [width * height, limits.maxPixels, 'pixel count'],
  ]) {
    if (value > max) throw new Error(`The image exceeds the ${name} limit.`)
  }
}

async function verifyOrientation(file, offset, length) {
  const error = () => new Error('The image orientation metadata could not be read safely.')
  if (length < 8) throw error()
  const view = await header(file, offset, 8)
  const order = view.getUint16(0)
  if (order !== 0x4949 && order !== 0x4d4d) throw error()
  const little = order === 0x4949
  if (view.getUint16(2, little) !== 42) throw error()
  const directory = view.getUint32(4, little)
  if (directory < 8 || directory + 2 > length) throw error()
  const count = (await header(file, offset + directory, 2)).getUint16(0, little)
  if (directory + 2 + count * 12 + 4 > length) throw error()
  const fields = await header(file, offset + directory + 2, count * 12)
  let found = false
  for (let index = 0; index < fields.byteLength; index += 12) {
    if (fields.getUint16(index, little) !== 274) continue
    const value = fields.getUint16(index + 8, little)
    if (found || fields.getUint16(index + 2, little) !== 3
        || fields.getUint32(index + 4, little) !== 1 || value < 1 || value > 8) throw error()
    found = true
  }
}

async function inspectJpeg(file, limits) {
  let offset = 2
  let dimensions
  const omit = []
  while (offset < file.size) {
    const mark = await header(file, offset, 2)
    if (mark.getUint8(0) !== 255) throw new Error('The JPEG header is malformed.')
    const kind = mark.getUint8(1)
    if (kind === 255) {
      offset += 1
      continue
    }
    if (kind === 218) break
    const length = (await header(file, offset + 2, 2)).getUint16(0)
    const end = offset + 2 + length
    if (length < 2 || end > file.size) throw new Error('The JPEG header is incomplete.')
    if (kind >= 192 && kind <= 207 && ![196, 200, 204].includes(kind)) {
      if (length < 8 || dimensions) throw new Error('The JPEG dimensions are ambiguous.')
      const frame = await header(file, offset + 5, 4)
      dimensions = { width: frame.getUint16(2), height: frame.getUint16(0) }
      validatePreviewSize(dimensions.width, dimensions.height, limits)
    }
    if (kind === 225 && length >= 8 && text(await header(file, offset + 4, 6), 0, 6) === 'Exif\0\0') {
      await verifyOrientation(file, offset + 10, length - 8)
      omit.push([offset, end])
    }
    offset = end
  }
  if (!dimensions || offset >= file.size) throw new Error('The JPEG dimensions could not be determined.')
  return { ...dimensions, omit, format: 'jpeg' }
}

async function inspectPng(file, limits) {
  const first = await header(file, 8, 16)
  if (first.getUint32(0) !== 13 || text(first, 4, 4) !== 'IHDR') throw new Error('The PNG header is malformed.')
  const width = first.getUint32(8), height = first.getUint32(12)
  validatePreviewSize(width, height, limits)
  const omit = []
  let endFound = false
  for (let offset = 33; offset < file.size;) {
    const chunk = await header(file, offset, 8)
    const length = chunk.getUint32(0)
    const kind = text(chunk, 4, 4)
    const end = offset + length + 12
    if (end > file.size) throw new Error('The PNG header is incomplete.')
    if (kind === 'eXIf') {
      await verifyOrientation(file, offset + 8, length)
      omit.push([offset, end])
    }
    // Keep the initial PNG raster even when a file has APNG animation chunks.
    if (['acTL', 'fcTL', 'fdAT'].includes(kind)) omit.push([offset, end])
    if (kind === 'IEND') {
      endFound = true
      break
    }
    offset = end
  }
  if (!endFound) throw new Error('The PNG is incomplete.')
  return { width, height, omit, format: 'png' }
}

export async function preparePreview(file, limits) {
  if (file.size > limits.maxBytes) throw new Error('The image exceeds the encoded byte limit.')
  const prefix = await header(file, 0, Math.min(file.size, 8))
  const png = prefix.byteLength === 8 && pngSignature.every((byte, i) => prefix.getUint8(i) === byte)
  const jpeg = prefix.byteLength >= 2 && prefix.getUint16(0) === 0xffd8
  if (!png && !jpeg) throw new Error('Select an image in JPEG or PNG format.')
  const { omit, ...metadata } = await (png ? inspectPng(file, limits) : inspectJpeg(file, limits))
  const parts = []
  let start = 0
  for (const [left, right] of omit) {
    parts.push(file.slice(start, left))
    start = right
  }
  parts.push(file.slice(start))
  // The display Blob has no auto-orientation metadata. Submission retains the original File.
  return { ...metadata, blob: new Blob(parts, { type: `image/${metadata.format}` }) }
}
