import { spawn, spawnSync, execFileSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { mkdtemp, readFile, readdir, rm, writeFile, mkdir } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { dirname, join, resolve, relative } from 'node:path'
import { createInterface } from 'node:readline/promises'
import { setTimeout as delay } from 'node:timers/promises'
import { fileURLToPath } from 'node:url'
import { parseArgs } from 'node:util'

const frontend = fileURLToPath(new URL('../../', import.meta.url))
const root = resolve(frontend, '..')
const outputDirectory = resolve(root, 'outputs/verification/ui-redesign')
const axeDirectory = resolve(frontend, 'node_modules/axe-core')
const defaultEdge = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
const tags = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22a', 'wcag22aa']

const states = {
  '/': [
    'analysis-empty', 'analysis-preview', 'analysis-classification', 'explanation-comparison',
    'explanation-selector', 'explanation-opacity', 'analysis-processing', 'analysis-validation-error',
    'explanation-error', 'gallery-loading', 'gallery-unavailable',
  ],
  '/research': [
    'research-loading', 'research-overview', 'research-details', 'research-curve-tables',
    'research-methodology', 'research-unavailable-section', 'research-retained-results',
  ],
}

const smokeSelectors = {
  'analysis-empty': '.drop-instruction',
  'research-overview': '#research-classification',
}

const sha256 = bytes => createHash('sha256').update(bytes).digest('hex')

function auditOrigin(value) {
  const url = new URL(value)
  if (url.protocol !== 'http:' || url.hostname !== '127.0.0.1' || !url.port ||
      url.href !== url.origin + '/') {
    throw new Error('Use a loopback Flask origin in the form http://127.0.0.1:PORT.')
  }
  return url.origin
}

function size(value) {
  if (!/^\d{1,4}x\d{1,4}$/.test(value)) throw new Error('Provide the viewport as WIDTHxHEIGHT.')
  const [width, height] = value.split('x').map(Number)
  if (width < 1 || height < 1) throw new Error('Viewport dimensions must be positive.')
  return { width, height }
}

async function installedBuild(origin, route, signal) {
  const dist = resolve(frontend, 'dist')
  const names = ['index.html', ...((await readdir(join(dist, 'assets'))).sort().map(name => 'assets/' + name))]
  const files = []
  for (const name of names) {
    const bytes = await readFile(join(dist, name))
    const url = origin + (name === 'index.html' ? route : '/' + name)
    const response = await fetch(url, {
      redirect: 'error',
      // The single-request server may still be finishing queued gallery downloads.
      signal: AbortSignal.any([signal, AbortSignal.timeout(45000)]),
    })
    if (!response.ok || sha256(Buffer.from(await response.arrayBuffer())) !== sha256(bytes)) {
      throw new Error('Flask must serve the current compiled frontend.')
    }
    files.push({ name, bytes: bytes.length, sha256: sha256(bytes) })
  }
  return { digest: sha256(JSON.stringify(files)), files }
}

async function waitFor(check, signal, timeout = 30000) {
  const deadline = Date.now() + timeout
  while (Date.now() < deadline) {
    signal.throwIfAborted()
    const value = await check()
    if (value) return value
    await delay(100, undefined, { signal })
  }
  throw new Error('Readiness timed out.')
}

function devtools(socket, signal, origin, blocked) {
  const pending = new Map()
  let id = 0
  const send = (method, params = {}) => new Promise((resolveCommand, rejectCommand) => {
    const seq = ++id
    if (socket.readyState !== WebSocket.OPEN) return rejectCommand(new Error('DevTools disconnected.'))
    const timer = setTimeout(() => {
      pending.delete(seq)
      rejectCommand(new Error('DevTools command timed out.'))
    }, 45000)
    pending.set(seq, { timer, resolveCommand, rejectCommand })
    try {
      socket.send(JSON.stringify({ id: seq, method, params }))
    } catch (error) {
      clearTimeout(timer)
      pending.delete(seq)
      rejectCommand(error)
    }
  })
  socket.addEventListener('message', event => {
    const message = JSON.parse(event.data)
    const entry = pending.get(message.id)
    if (entry) {
      clearTimeout(entry.timer)
      pending.delete(message.id)
      if (message.error) entry.rejectCommand(new Error('DevTools rejected a command.'))
      else entry.resolveCommand(message.result)
    }
    if (message.method === 'Fetch.requestPaused') {
      const { requestId, request } = message.params
      const allowed = new URL(request.url).origin === origin
      if (!allowed) blocked.count++
      const method = allowed ? 'Fetch.continueRequest' : 'Fetch.failRequest'
      const params = allowed ? { requestId } : { requestId, errorReason: 'BlockedByClient' }
      send(method, params).catch(() => socket.close())
    }
  })
  socket.addEventListener('close', () => {
    for (const { timer, rejectCommand } of pending.values()) {
      clearTimeout(timer)
      rejectCommand(new Error('DevTools disconnected.'))
    }
    pending.clear()
  })
  signal.addEventListener('abort', () => socket.close(), { once: true })
  return send
}

// This function runs inside Edge. Only static rule metadata and structural locators leave the page.
async function scanPage(selectedTags) {
  const componentNames = {
    '.site-header': 'Shared header',
    '.selection-panel': 'Image selection',
    '.active-model': 'Active model',
    '.classification-result': 'Classification result',
    '.explanation': 'Grad-CAM comparison',
    '.gallery': 'Research gallery',
    '.research-overview': 'Research overview',
    'section[aria-labelledby="research-classification"]': 'Classification research results',
    'section[aria-labelledby="research-localization"]': 'Localization research results',
    'section[aria-labelledby="research-faithfulness"]': 'Faithfulness research results',
    'section[aria-labelledby="research-sanity"]': 'Randomization research results',
    '.research-dashboard': 'Research dashboard',
    '.analysis-page': 'Analysis workspace',
  }
  const locate = element => {
    const component = Object.entries(componentNames).find(([selector]) => element?.closest(selector))
    if (!element) return { component: 'Page or nested document', selector: null }
    // Standard element names and positions avoid leaking ids, URLs, attribute values or content.
    const path = []
    for (let node = element; node && node !== document.documentElement; node = node.parentElement) {
      const tag = /^[a-z][a-z0-9]*$/.test(node.localName) ? node.localName : '*'
      path.unshift(tag + ':nth-child(' + (Array.from(node.parentElement?.children ?? []).indexOf(node) + 1) + ')')
    }
    return { component: component?.[1] ?? 'Page', selector: path.join(' > ') || 'html' }
  }
  const categories = ['passes', 'violations', 'incomplete', 'inapplicable']
  const catalogue = window.axe.getRules()
  const result = await window.axe.run(document, {
    runOnly: { type: 'tag', values: selectedTags },
    elementRef: true,
  })
  const summarize = rule => ({
    id: rule.id,
    description: rule.description,
    impact: rule.impact ?? null,
    tags: rule.tags,
    nodes: rule.nodes.map(node => ({
      ...locate(node.element),
      impact: node.impact ?? null,
      checks: [...node.any, ...node.all, ...node.none].map(check => ({
        id: check.id, impact: check.impact ?? null,
      })),
    })),
  })
  const matchedRules = catalogue.filter(rule => rule.tags.some(tag => selectedTags.includes(tag)))
  return {
    axeVersion: window.axe.version,
    selectedTags,
    absentTags: selectedTags.filter(tag => !catalogue.some(rule => rule.tags.includes(tag))),
    matchingRuleIds: matchedRules.map(rule => rule.ruleId).sort(),
    activeRuleIds: [...new Set(categories.flatMap(category => result[category].map(rule => rule.id)))].sort(),
    results: Object.fromEntries(categories.map(category => [category, result[category].map(summarize)])),
    route: location.pathname,
    viewport: { width: innerWidth, height: innerHeight },
    scheme: matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light',
  }
}

/** Use prepare callbacks for controlled, transient states. They receive the test-only CDP session. */
export async function runAudit({
  origin: target, route, state, viewport, scheme = 'light', edge = defaultEdge,
  beforeNavigate, prepare, interactive = false,
}) {
  const origin = auditOrigin(target)
  const metrics = size(viewport)
  if (!Object.hasOwn(states, route) || !states[route].includes(state)) throw new Error('State does not match its route.')
  if (!['light', 'dark'].includes(scheme)) throw new Error('Theme preference must be light or dark.')
  if (!smokeSelectors[state] && !prepare && !interactive) {
    throw new Error('Use interactive preparation or a controlled state callback for this state.')
  }

  const report = {
    execution: 'failed',
    ruleOutcome: 'not-run',
    route, state, origin, selectedTags: tags,
    statePreparation: prepare || beforeNavigate ? 'controlled' : interactive ? 'interactive' : 'live-smoke',
    requestedViewport: metrics,
    viewportMethod: 'DevTools CSS viewport emulation at device scale factor 1',
    requestedThemePreference: scheme,
    isolation: { temporaryProfile: true, proxyBypass: origin, blockedRequests: 0 },
    cleanup: { browserExited: false, profileRemoved: false },
  }
  let phase = 'verify-build-and-dependency'
  let profile, browser, socket, stop, closeBrowser
  const controller = new AbortController()
  const interrupt = () => controller.abort()
  process.once('SIGINT', interrupt)
  process.once('SIGTERM', interrupt)
  const { signal } = controller
  try {
    report.sourceRevision = execFileSync('git', ['rev-parse', 'HEAD'], { cwd: root, encoding: 'utf8' }).trim()
    report.build = await installedBuild(origin, route, signal)
    const metadata = JSON.parse(await readFile(join(axeDirectory, 'package.json'), 'utf8'))
    if (metadata.version !== '4.13.0') throw new Error('Expected the pinned local axe-core package.')
    const axe = await readFile(join(axeDirectory, 'axe.min.js'), 'utf8')
    report.axeScriptSha256 = sha256(axe)
    phase = 'launch-isolated-edge'
    signal.throwIfAborted()
    profile = await mkdtemp(join(tmpdir(), 'lesioncam-edge-audit-'))
    browser = spawn(edge, [
      ...(interactive ? [] : ['--headless=new', '--disable-gpu', '--disable-gpu-compositing']),
      '--remote-debugging-port=0', '--remote-debugging-address=127.0.0.1',
      '--proxy-server=http://127.0.0.1:1', '--proxy-bypass-list=<-loopback>;' + origin,
      '--disable-background-networking', '--disable-sync', '--no-first-run',
      '--user-data-dir=' + profile, 'about:blank',
    ], { windowsHide: !interactive, stdio: 'ignore' })
    let launchError
    stop = new Promise(done => {
      browser.once('exit', done)
      browser.once('error', error => { launchError = error; done() })
    })
    const port = await waitFor(async () => {
      if (launchError || browser.exitCode !== null) throw new Error('Edge could not start in isolation.')
      const text = await readFile(join(profile, 'DevToolsActivePort'), 'utf8').catch(() => '')
      return /^\d+/.exec(text)?.[0]
    }, signal)
    phase = 'connect-loopback-devtools'
    const debuggerOrigin = 'http://127.0.0.1:' + port
    const targets = await fetch(debuggerOrigin + '/json/list', { redirect: 'error', signal }).then(r => r.json())
    const page = targets.find(target => target.type === 'page' && target.url === 'about:blank')
    const endpoint = new URL(page?.webSocketDebuggerUrl)
    if (endpoint.origin !== 'ws://127.0.0.1:' + port || !endpoint.pathname.startsWith('/devtools/page/')) {
      throw new Error('Expected the isolated loopback Edge debugger.')
    }
    socket = new WebSocket(endpoint)
    await waitFor(() => {
      if (socket.readyState === WebSocket.CLOSED) throw new Error('DevTools connection failed.')
      return socket.readyState === WebSocket.OPEN
    }, signal)
    const blocked = { count: 0 }
    const send = devtools(socket, signal, origin, blocked)
    closeBrowser = () => send('Browser.close')
    const evaluate = async expression => {
      const reply = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true })
      if (reply.exceptionDetails) throw new Error('The browser evaluation failed.')
      return reply.result.value
    }
    const version = await send('Browser.getVersion')
    report.edgeVersion = /(?:Edg|Edge)\/(\d+(?:\.\d+)+)/.exec(version.product + ' ' + version.userAgent)?.[1]
    if (!report.edgeVersion) throw new Error('Expected Microsoft Edge.')
    await send('Page.enable')
    await send('Fetch.enable', { patterns: [{ urlPattern: 'http://*' }, { urlPattern: 'https://*' }] })
    await send('Emulation.setDeviceMetricsOverride', { ...metrics, deviceScaleFactor: 1, mobile: false })
    await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: scheme }] })
    phase = 'prepare-rendered-state'
    const scan = async () => {
      if (await evaluate('window.axe?.version ?? null') !== metadata.version) {
        await evaluate(axe + '\n;void 0')
      }
      const result = await evaluate('(' + scanPage.toString() + ')(' + JSON.stringify(tags) + ')')
      if (result.axeVersion !== metadata.version || result.activeRuleIds.length === 0) {
        throw new Error('Audit result identity mismatch.')
      }
      return result
    }
    const pageTools = {
      send, evaluate, scan, waitFor: (check, timeout) => waitFor(check, signal, timeout),
    }
    if (beforeNavigate) await beforeNavigate(pageTools)
    const navigation = await send('Page.navigate', { url: origin + route })
    if (navigation.errorText) throw new Error('Compiled Flask route navigation failed.')
    await waitFor(() => evaluate('location.origin + location.pathname === ' + JSON.stringify(origin + route) +
      ' && !!document.querySelector("main")').catch(() => false), signal)
    if (prepare) await prepare(pageTools)
    if (interactive) {
      const cli = createInterface({ input: process.stdin, output: process.stdout })
      try {
        await cli.question('Prepare the named state using authorized fixtures, then press Enter to audit. ', { signal })
      } finally {
        cli.close()
      }
    } else if (smokeSelectors[state] && !prepare && !beforeNavigate) {
      const selector = JSON.stringify(smokeSelectors[state])
      await waitFor(() => evaluate('!!document.querySelector(' + selector + ') && !document.querySelector("main [role=status]")'), signal)
    }
    phase = 'execute-and-project-axe-results'
    const result = await scan()
    if (result.route !== route ||
        result.viewport.width !== metrics.width || result.viewport.height !== metrics.height ||
        result.scheme !== scheme) {
      throw new Error('Audit result identity mismatch.')
    }
    Object.assign(report, result)
    report.ruleOutcome = result.results.violations.length ? 'violations' :
      result.results.incomplete.length ? 'manual-review' : 'no-automated-findings'
    report.isolation.blockedRequests = blocked.count
    report.execution = 'completed'
  } catch (error) {
    report.failurePhase = phase
    report.failureKind = error?.name === 'TimeoutError' ? 'timed-out' :
      signal.aborted ? 'interrupted' : 'phase-failed'
  } finally {
    if (closeBrowser && socket.readyState === WebSocket.OPEN) {
      await Promise.race([closeBrowser().catch(() => {}), delay(2500)])
    }
    socket?.close()
    if (browser?.pid && browser.exitCode === null && browser.signalCode === null) {
      await Promise.race([stop, delay(2500)])
      if (browser.exitCode === null && browser.signalCode === null) {
        // Escalate cleanup only for the Edge process this invocation started.
        spawnSync('taskkill.exe', ['/PID', String(browser.pid), '/T', '/F'], {
          timeout: 5000, windowsHide: true, stdio: 'ignore',
        })
        await Promise.race([stop, delay(2500)])
      }
    }
    report.cleanup.browserExited = !browser?.pid || browser.exitCode !== null || browser.signalCode !== null
    if (profile) {
      report.cleanup.profileRemoved = await rm(profile, { recursive: true, force: true, maxRetries: 10 })
        .then(() => true, () => false)
    } else report.cleanup.profileRemoved = true
    if (!report.cleanup.browserExited || !report.cleanup.profileRemoved) {
      report.execution = 'failed'
      report.failurePhase ??= 'cleanup'
    }
    process.removeListener('SIGINT', interrupt)
    process.removeListener('SIGTERM', interrupt)
  }
  return report
}

async function main() {
  const { values } = parseArgs({ options: {
    origin: { type: 'string', default: 'http://127.0.0.1:5001' },
    route: { type: 'string', default: '/' },
    state: { type: 'string' },
    viewport: { type: 'string', default: '1440x900' },
    scheme: { type: 'string', default: 'light' },
    edge: { type: 'string' },
    output: { type: 'string', default: 'accessibility-smoke.json' },
    interactive: { type: 'boolean', default: false },
    help: { type: 'boolean', default: false },
  } })
  if (values.help) {
    console.log('node frontend/tests/browser/accessibility.mjs [--origin http://127.0.0.1:PORT] [--route /|/research]')
    console.log('  [--viewport WIDTHxHEIGHT] [--scheme light|dark] [--output NAME.json] [--edge PATH]')
    console.log('  [--state STATE --interactive] (visible Edge provides time to prepare the state)')
    for (const [route, names] of Object.entries(states)) console.log(route, names.join(', '))
    return
  }
  if (!/^[a-z0-9][a-z0-9-]*\.json$/i.test(values.output)) throw new Error('Use a JSON filename for --output.')
  const { output, ...options } = values
  options.state ??= options.route === '/' ? 'analysis-empty' : 'research-overview'
  const report = await runAudit(options)
  await mkdir(outputDirectory, { recursive: true })
  const path = join(outputDirectory, output)
  await writeFile(path, JSON.stringify(report, null, 2) + '\n')
  console.log(JSON.stringify({
    execution: report.execution, ruleOutcome: report.ruleOutcome, failurePhase: report.failurePhase,
    counts: Object.fromEntries(Object.entries(report.results ?? {}).map(([name, rules]) => [name, rules.length])),
    output: relative(root, path),
  }))
  if (report.execution !== 'completed') process.exitCode = 1
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().catch(() => {
    console.error('Invalid audit arguments or report could not be written. See --help.')
    process.exitCode = 1
  })
}
