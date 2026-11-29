import React from 'react'
import { render, screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { Shell } from '../src/Shell.jsx'
import { apiJson } from '../src/api.js'

test.each([['/', 'Image analysis'], ['/research', 'Historical Run 3 results']])(
  'renders the shell at %s',
  (pathname, title) => {
    render(<Shell pathname={pathname} />)
    expect(screen.getByRole('heading', { name: title })).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Research' }).getAttribute('href')).toBe('/research')
  },
)

test('shows a visible error when the backend cannot be reached', async () => {
  vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('offline')))
  render(<Shell pathname="/" />)
  screen.getByRole('button', { name: 'Check backend' }).click()
  expect((await screen.findByRole('alert')).textContent).toBe('Cannot reach the LesionCAM backend.')
})

test('preserves status and the public error message for an HTTP failure', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
    ok: false,
    status: 403,
    json: async () => ({ error: { code: 'invalid_request', message: 'Use the local address.' } }),
  }))
  await expect(apiJson('/api/health')).rejects.toMatchObject({
    status: 403,
    code: 'invalid_request',
    message: 'Use the local address.',
  })
})
