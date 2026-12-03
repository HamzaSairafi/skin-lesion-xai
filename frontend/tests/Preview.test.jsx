import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, expect, test } from 'vitest'
import { Analysis } from '../src/Analysis.jsx'
import { preparePreview } from '../src/preview.js'
import { backend, browserMocks, file, LIMITS, png } from './analysisFixtures.js'

beforeEach(browserMocks)

function tiff(orientation) {
  return [73, 73, 42, 0, 8, 0, 0, 0, 1, 0, 18, 1, 3, 0, 1, 0, 0, 0, orientation, 0, 0, 0, 0, 0, 0, 0]
}

function jpeg(orientation) {
  const exif = [69, 120, 105, 102, 0, 0, ...tiff(orientation)]
  return Uint8Array.from([255, 216, 255, 225, 0, exif.length + 2, ...exif,
    255, 192, 0, 11, 8, 0, 6, 0, 8, 1, 1, 17, 0, 255, 218])
}

test.each([2, 3, 4, 5, 6, 7, 8])('removes JPEG EXIF orientation %s only from preview bytes', async orientation => {
  const raw = jpeg(orientation)
  const original = file(raw, 'wrong.png')
  const preview = await preparePreview(original, LIMITS)
  expect(preview).toMatchObject({ width: 8, height: 6, format: 'jpeg' })
  expect(await original.arrayBuffer()).toEqual(raw.buffer)
  expect(new Uint8Array(await preview.blob.arrayBuffer())).toEqual(raw.filter((_, i) => i < 2 || i >= 38))
})

test('removes PNG eXIf metadata and preserves initial raster dimensions', async () => {
  const raw = png(8, 6, [['eXIf', tiff(8)]])
  const original = file(raw, 'wrong.jpg')
  const preview = await preparePreview(original, LIMITS)
  expect(preview).toMatchObject({ width: 8, height: 6, format: 'png' })
  expect(await original.arrayBuffer()).toEqual(raw.buffer)
  expect(new Uint8Array(await preview.blob.arrayBuffer())).toEqual(png())
})

test('previews the initial raster of an animated PNG', async () => {
  const preview = await preparePreview(file(png(8, 6, [['acTL', [0]], ['fcTL', [0]], ['fdAT', [0]]])), LIMITS)
  expect(new Uint8Array(await preview.blob.arrayBuffer())).toEqual(png())
})

test.each([[9, 4, /width/i], [4, 9, /height/i], [8, 7, /pixel/i]])(
  'rejects dimensions %s × %s before creating an image URL', async (width, height, message) => {
    backend()
    render(<Analysis />)
    const input = screen.getByLabelText('Dermoscopic image')
    await waitFor(() => expect(input.disabled).toBe(false))
    fireEvent.change(input, { target: { files: [file(png(width, height))] } })
    expect((await screen.findByRole('alert')).textContent).toMatch(message)
    expect(URL.createObjectURL).not.toHaveBeenCalled()
  },
)

test('checks encoded size before reading and permits an image at every inclusive bound', async () => {
  const bytes = png()
  const limits = { ...LIMITS, maxBytes: bytes.length, maxHeight: 6 }
  const exact = file(bytes)
  expect(await preparePreview(exact, limits)).toMatchObject({ width: 8, height: 6 })
  const above = { size: bytes.length + 1, slice() { throw Error('Unexpected read') } }
  await expect(preparePreview(above, limits)).rejects.toThrow(/byte limit/)
})

test('rejects unsupported signatures and unsafe orientation metadata', async () => {
  await expect(preparePreview(file(Uint8Array.from([1, 2, 3])), LIMITS)).rejects.toThrow(/JPEG or PNG/)
  await expect(preparePreview(file(jpeg(9)), LIMITS)).rejects.toThrow(/orientation/i)
  await expect(preparePreview(file(png(8, 6, [['eXIf', [0, 1, 2]]])), LIMITS)).rejects.toThrow(/orientation/i)
})

test('decoder failure revokes the current URL and leaves selection available', async () => {
  backend()
  render(<Analysis />)
  const input = screen.getByLabelText('Dermoscopic image')
  await waitFor(() => expect(input.disabled).toBe(false))
  fireEvent.change(input, { target: { files: [file()] } })
  fireEvent.error(await screen.findByRole('img', { name: 'Selected image preview' }))
  expect((await screen.findByRole('alert')).textContent).toMatch(/preview/i)
  expect(URL.revokeObjectURL).toHaveBeenCalledTimes(1)
  expect(input.disabled).toBe(false)
})

test.each(['browse', 'drop'])('%s uses the same raw-raster preview and validation limits', async method => {
  const requests = backend()
  render(<Analysis />)
  const input = screen.getByLabelText('Dermoscopic image')
  await waitFor(() => expect(input.disabled).toBe(false))
  const choose = image => method === 'browse'
    ? fireEvent.change(input, { target: { files: [image] } })
    : fireEvent.drop(screen.getByRole('region', { name: 'Select an image' }), { dataTransfer: { files: [image] } })

  const raw = png(8, 6, [['eXIf', tiff(8)]])
  const original = file(raw)
  choose(original)
  const preview = await screen.findByRole('img', { name: 'Selected image preview' })
  expect([preview.width, preview.height]).toEqual([8, 6])
  const [[displayBlob]] = URL.createObjectURL.mock.calls
  expect(new Uint8Array(await displayBlob.arrayBuffer())).toEqual(png())
  expect(new Uint8Array(await original.arrayBuffer())).toEqual(raw)

  for (const [image, reason] of [
    [file(png(9, 4)), /width limit/i],
    [file(png().slice(0, -6)), /incomplete/i],
    [file(Uint8Array.from([0, 1, 2, 3])), /JPEG or PNG/i],
    [file(new Uint8Array(LIMITS.maxBytes + 1)), /byte limit/i],
  ]) {
    choose(image)
    await waitFor(() => expect(screen.getByRole('alert').textContent).toMatch(reason))
    expect(screen.queryByRole('img', { name: 'Selected image preview' })).toBeNull()
    expect(URL.createObjectURL).toHaveBeenCalledOnce()
  }
  expect(requests.mock.calls.some(([, options]) => options.method === 'POST')).toBe(false)
})
