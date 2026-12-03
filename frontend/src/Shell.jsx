import { useEffect, useState } from 'react'
import { flushSync } from 'react-dom'
import { Analysis } from './Analysis.jsx'
import { ResearchDashboard } from './ResearchDashboard.jsx'

export function Shell({ pathname = window.location.pathname }) {
  const research = pathname === '/research'
  const [pageActive, setPageActive] = useState(true)

  useEffect(() => {
    document.title = research ? 'Research results | LesionCAM' : 'Image analysis | LesionCAM'
  }, [research])

  useEffect(() => {
    // A document can be frozen for Back/Forward before React normally renders again.
    // Unmount synchronously to let each page release the resources it owns.
    const leave = () => flushSync(() => setPageActive(false))
    const restore = (event) => {
      if (event.persisted) setPageActive(true)
    }
    window.addEventListener('pagehide', leave)
    window.addEventListener('pageshow', restore)
    return () => {
      window.removeEventListener('pagehide', leave)
      window.removeEventListener('pageshow', restore)
    }
  }, [])

  return (
    <>
      <a className="skip-link" href="#main-content">Skip to main content</a>
      <header className="site-header">
        <div className="site-header-inner">
          <div className="site-brand">
            <span className="site-name">LesionCAM</span>
            <span className="site-context">Academic research</span>
          </div>
          <nav className="site-navigation" aria-label="Main">
            <a href="/" aria-current={research ? undefined : 'page'}>Analysis</a>
            <a href="/research" aria-current={research ? 'page' : undefined}>Research</a>
          </nav>
        </div>
      </header>
      {pageActive && (research ? <ResearchDashboard /> : <Analysis />)}
    </>
  )
}
