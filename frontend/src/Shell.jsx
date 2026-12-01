import { Analysis } from './Analysis.jsx'
import { ResearchDashboard } from './ResearchDashboard.jsx'

export function Shell({ pathname = window.location.pathname }) {
  const research = pathname === '/research'

  return (
    <>
      <nav aria-label="LesionCAM">
        <a href="/" aria-current={research ? undefined : 'page'}>Analyze</a>
        {' · '}
        <a href="/research" aria-current={research ? 'page' : undefined}>Research</a>
      </nav>
      {research ? <ResearchDashboard /> : <Analysis />}
    </>
  )
}
