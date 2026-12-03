import React from 'react'
import { act, render, screen, within } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { Shell } from '../src/Shell.jsx'
import { apiJson } from '../src/api.js'

test.each([['/', 'Image analysis'], ['/research', 'Historical Run 3 results']])(
  'renders the shell at %s',
  (pathname, title) => {
    render(<Shell pathname={pathname} />)
    expect(screen.getByRole('heading', { name: title })).toBeTruthy()
    expect(document.title).toBe(pathname === '/' ? 'Image analysis | LesionCAM' : 'Research results | LesionCAM')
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

test.each([['/', 'Analysis'], ['/research', 'Research']])(
  'provides accessible navigation and a skip destination on %s',
  (pathname, currentPage) => {
    vi.stubGlobal('fetch', vi.fn(() => new Promise(() => {})))
    render(<Shell pathname={pathname} />)

    const header = screen.getByRole('banner')
    expect(within(header).getByText('LesionCAM')).toBeTruthy()
    expect(within(header).getByText('Academic research')).toBeTruthy()
    const navigation = within(header).getByRole('navigation', { name: 'Main' })
    expect(within(navigation).getByRole('link', { name: 'Analysis' }).getAttribute('href')).toBe('/')
    expect(within(navigation).getByRole('link', { name: 'Research' }).getAttribute('href')).toBe('/research')
    const currentLinks = within(navigation).getAllByRole('link', { current: 'page' })
    expect(currentLinks).toEqual([within(navigation).getByRole('link', { name: currentPage })])

    const skip = screen.getByRole('link', { name: 'Skip to main content' })
    const [main] = screen.getAllByRole('main')
    expect(screen.getAllByRole('main')).toHaveLength(1)
    expect(skip.getAttribute('href')).toBe('#' + main.id)
    expect(main.tabIndex).toBe(-1)
    main.focus()
    expect(document.activeElement).toBe(main)
  },
)

test.each([['/', '/api/model'], ['/research', '/api/research']])(
  'hands off departure and restoration to the page owner on %s',
  async (pathname, requestPath) => {
    const requests = []
    vi.stubGlobal('fetch', vi.fn((url, options) => new Promise(resolve => {
      if (url === requestPath) requests.push({ signal: options.signal, resolve })
    })))
    const view = render(<Shell pathname={pathname} />)
    expect(requests).toHaveLength(1)
    const firstMain = screen.getByRole('main')

    // Synthetic events check the Shell handoff. Native links and history are browser checks.
    act(() => window.dispatchEvent(new PageTransitionEvent('pagehide', { persisted: true })))
    expect(requests[0].signal.aborted).toBe(true)
    expect(screen.queryByRole('main')).toBeNull()
    act(() => window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true })))
    expect(requests).toHaveLength(2)
    expect(screen.getByRole('main')).not.toBe(firstMain)
    expect(requests[1].signal.aborted).toBe(false)

    await act(async () => requests[0].resolve({
      ok: false, status: 503, json: async () => ({ error: { message: 'Obsolete failure' } }),
    }))
    expect(screen.queryByText('Obsolete failure')).toBeNull()
    view.unmount()
    expect(requests[1].signal.aborted).toBe(true)
  },
)
