// Identify or close the isolated Edge instance via its loopback DevTools port.
import { readFile } from 'node:fs/promises'

const [portFile, action] = process.argv.slice(2)
const [port, path] = (await readFile(portFile, 'utf8')).trim().split(/\r?\n/)
if (!/^\d+$/.test(port) || !path.startsWith('/devtools/browser/')) throw Error('Invalid Edge port file')
const socket = new WebSocket(`ws://127.0.0.1:${port}${path}`)
const watchdog = setTimeout(() => process.exit(1), 5000)
socket.addEventListener('open', () => socket.send(JSON.stringify({
  id: 1, method: action === 'close' ? 'Browser.close' : 'SystemInfo.getProcessInfo',
})))
socket.addEventListener('message', ({data}) => {
  const response = JSON.parse(data)
  if (response.id !== 1) return
  if (response.error) throw Error(response.error.message)
  if (action === 'pid') {
    const browser = response.result.processInfo.find(process => process.type === 'browser')
    if (!browser) throw Error('Missing Edge browser process')
    console.log(browser.id)
  }
  clearTimeout(watchdog)
  socket.close()
})
socket.addEventListener('close', () => {
  if (action === 'close') clearTimeout(watchdog)
})
