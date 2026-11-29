import { useState } from 'react'
import { apiJson } from './api.js'
import { ResearchDashboard } from './ResearchDashboard.jsx'

export function Shell({ pathname = window.location.pathname }) {
  const [status, setStatus] = useState(null)
  const research = pathname === '/research'

  async function checkBackend() {
    setStatus({ pending: true, message: 'Checking backend…' })
    try {
      const health = await apiJson('/api/health')
      if (health.status !== 'ok') throw new Error('Unexpected backend health response.')
      setStatus({ message: 'Backend is reachable.' })
    } catch (error) {
      setStatus({ error: true, message: error.message })
    }
  }

  return (
    <>
      <nav aria-label="LesionCAM">
        <a href="/" aria-current={research ? undefined : 'page'}>Analyze</a>
        {' · '}
        <a href="/research" aria-current={research ? 'page' : undefined}>Research</a>
      </nav>
      {research ? <ResearchDashboard /> : <main>
        <h1>Image analysis</h1>
        <p>Available in a later application batch.</p>
        <button onClick={checkBackend} disabled={status?.pending}>Check backend</button>
        {status && <p role={status.error ? 'alert' : 'status'}>{status.message}</p>}
      </main>}
    </>
  )
}
