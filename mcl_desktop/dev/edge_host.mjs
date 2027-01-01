// A stand-in for the Tauri host, to look at the interface without a Tauri window. It is a tool of the author, not a way to use MCL.
//
// It opens the installed Edge without a window (the engine of WebView2), serves build/desktop from memory at the address that Tauri uses and with the
// CSP of Tauri.toml, and passes the same command, `ask`, on to the real bridge. It talks to Edge over a pipe: no port, no HTTP server. Any
// request to another address is refused and counted. It ends only the two processes that it started, by their handles. No more than TURNS
// of them are open at the same time on this computer: the next one waits.
import { spawn } from 'node:child_process'
import { mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { constants, setPriority } from 'node:os'
import { dirname, extname, join, normalize, sep } from 'node:path'
import { fileURLToPath } from 'node:url'

const HERE = dirname(fileURLToPath(import.meta.url)), ROOT = join(HERE, '..', '..'), DIST = process.env.MCL_WEB_OUT || join(ROOT, 'build', 'desktop'), ORIGIN = 'http://tauri.localhost/'
const EDGE = join(process.env['ProgramFiles(x86)'], 'Microsoft', 'Edge', 'Application', 'msedge.exe'), PROTOCOL = 'mcl-desktop/0.2', TURNS = 2
const CSP = /^csp = "(.+)"$/m.exec(readFileSync(join(HERE, '..', 'host', 'Tauri.toml'), 'utf8'))[1]
const TYPES = { '.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.txt': 'text/plain; charset=utf-8', '.ico': 'image/x-icon' }
const PRELUDE = `(() => { const wait = new Map(); let n = 0
  window.__answer = (id, ok, value) => { const [yes, no] = wait.get(id); wait.delete(id); ok ? yes(value) : no(value) }
  window.__TAURI__ = { core: { invoke: (cmd, args) => new Promise((yes, no) => { wait.set(++n, [yes, no]); __host(JSON.stringify({ id: n, cmd, args })) }) } } })()`
export const sleep = ms => new Promise(r => setTimeout(r, ms))

async function turn() {                                         // one folder for each turn, with the process that has it
  const all = process.env.MCL_TURNS || join(ROOT, 'build', 'turns')      // the same folder for several copies of the sources, so that they share the turns
  mkdirSync(all, { recursive: true })
  for (;; await sleep(400)) for (let k = 0; k < TURNS; k++) {
    const mine = join(all, String(k)), who = join(mine, 'pid')
    try { mkdirSync(mine); writeFileSync(who, String(process.pid)); return () => rmSync(mine, { recursive: true, force: true }) } catch { /* somebody has it */ }
    let alive = true
    try { process.kill(Number(readFileSync(who, 'utf8')), 0) } catch (e) { alive = e.code !== 'ESRCH' }      // signal 0 only asks
    if (!alive) rmSync(mine, { recursive: true, force: true })
  }
}

class Bridge {                                                  // what src/main.rs does, in the same order and with the same limits
  live = null
  turn = Promise.resolve()
  falls = []                                                    // each time that it was given up: why, after how long, and how the process ended
  constructor(folder) { this.folder = folder }                  // where its temporary files go: what it leaves there can be seen
  ask(op, args) { const mine = this.turn.then(() => this.one(op, args)); this.turn = mine.catch(() => {}); return mine }
  async one(op, args) {
    try {
      if (!this.live) await this.start()
      const id = ++this.live.n
      this.live.child.stdin.write(JSON.stringify({ v: PROTOCOL, id, op, args }) + '\n')
      const d = JSON.parse(await this.line(20000))
      if (d.v !== PROTOCOL || d.id !== id) throw new Error('out of step')
      if (d.ok) return d.result
      throw d.error
    } catch (e) {
      if (e?.code && !(e instanceof Error)) throw e
      const { child, since } = this.live ?? {}
      await this.end()
      this.falls.push(`${op}: ${e?.message} after ${Date.now() - since} ms, exit ${child?.exitCode ?? child?.signalCode}`)
      throw { code: 'BRIDGE_DOWN', retryable: true }
    }
  }
  async start() {
    const { SYSTEMROOT, PATH } = process.env
    const child = spawn(process.env.MCL_PYTHON ?? 'python', ['-I', '-B', join(HERE, '..', 'bridge', 'run.py'), '--synthetic'], { env: { SYSTEMROOT, PATH, TEMP: this.folder, TMP: this.folder }, stdio: ['pipe', 'pipe', 'ignore'], windowsHide: true })
    try { setPriority(child.pid, constants.priority.PRIORITY_NORMAL) } catch { /* it already ended */ }       // the room drawn without a graphics card must not leave it waiting
    this.live = { child, since: Date.now(), n: 0, lines: [], rest: '', wake: null, closed: false }
    const live = this.live, stir = () => { live.wake?.(); live.wake = null }
    child.stdout.setEncoding('utf8')
    child.stdout.on('data', d => { const parts = (live.rest + d).split('\n'); live.rest = parts.pop(); live.lines.push(...parts); stir() })
    child.on('close', () => { live.closed = true; stir() })
    child.on('error', () => { live.closed = true; stir() })
    child.stdin.on('error', () => {})
    if (!JSON.parse(await this.line(30000)).ready) throw new Error('not ready')
  }
  async line(ms) {
    const live = this.live, until = Date.now() + ms
    while (!live.lines.length) {
      if (live.closed || Date.now() > until) throw new Error('no answer')
      await Promise.race([new Promise(r => { live.wake = r }), sleep(Math.max(1, until - Date.now()))])
    }
    return live.lines.shift()
  }
  async end() {
    const live = this.live
    this.live = null
    if (!live) return
    live.child.stdin.end()                                      // it sees the end of its input, removes its folder and ends
    for (let k = 0; k < 40 && !live.closed; k++) await sleep(50)
    if (!live.closed) live.child.kill()
  }
}

export async function open({ width = 1600, height = 900, webgl = true, debugWorkers = true, change = (name, body) => body } = {}) {
  setPriority(constants.priority.PRIORITY_BELOW_NORMAL)         // of this process; the ones it starts inherit it
  const free = await turn()
  const own = mkdtempSync(join(process.env.TEMP, 'mcl-review-')), profile = join(own, 'edge'), desk = join(own, 'bridge'), bridge = new Bridge(desk), outside = [], problems = [], workers = new Set()
  mkdirSync(desk)
  const edge = spawn(EDGE, ['--headless=new', '--remote-debugging-pipe', `--user-data-dir=${profile}`, '--no-first-run', '--no-default-browser-check', '--disable-background-networking',
    '--disable-component-update', '--disable-sync', '--disable-extensions', '--disable-default-apps', '--host-resolver-rules=MAP * ~NOTFOUND', '--mute-audio', `--window-size=${width},${height}`,
    ...(webgl ? ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] : ['--disable-gpu', '--disable-software-rasterizer']), 'about:blank'], { stdio: ['ignore', 'ignore', 'ignore', 'pipe', 'pipe'], windowsHide: true })
  const gone = new Promise(r => edge.on('close', r)), waiting = new Map()
  let n = 0, rest = Buffer.alloc(0), closing = false
  const send = (method, params = {}, sessionId) => new Promise((yes, no) => { waiting.set(++n, [yes, no]); edge.stdio[3].write(JSON.stringify({ id: n, method, params, sessionId }) + '\0') })
  edge.stdio[3].on('error', () => {})
  edge.stdio[4].on('data', d => {
    rest = Buffer.concat([rest, d])
    for (let at; (at = rest.indexOf(0)) >= 0;) {
      const m = JSON.parse(rest.subarray(0, at).toString('utf8'))
      rest = rest.subarray(at + 1)
      if (m.id) { const [yes, no] = waiting.get(m.id); waiting.delete(m.id); m.error ? no(new Error(m.error.message)) : yes(m.result) } else event(m).catch(e => { if (!closing && !e.message.includes('InterceptionId') && !(m.method === 'Target.attachedToTarget' && e.message.includes('Session with given id not found'))) problems.push(`stand-in: ${m.method}: ${e.message}`) })
    }
  })
  const watch = async (session, page) => {                       // what a worker loads is asked by its page: it has no Fetch of its own
    if (page) await send('Fetch.enable', { patterns: [{ urlPattern: '*' }] }, session)
    await send('Runtime.enable', {}, session)
    if (debugWorkers) await send('Target.setAutoAttach', { autoAttach: true, waitForDebuggerOnStart: true, flatten: true }, session)
  }
  async function event({ method, params: p, sessionId }) {
    if (method === 'Fetch.requestPaused') {
      const url = p.request.url, name = url === ORIGIN ? 'index.html' : url.slice(ORIGIN.length).split(/[?#]/)[0], file = normalize(join(DIST, name))
      if (!url.startsWith(ORIGIN) || !file.startsWith(normalize(DIST) + sep)) { outside.push(url.slice(0, 200)); return send('Fetch.failRequest', { requestId: p.requestId, errorReason: 'BlockedByClient' }, sessionId) }
      let body = null
      try { body = change(name, readFileSync(file)) } catch { /* 404 */ }
      return send('Fetch.fulfillRequest', { requestId: p.requestId, responseCode: body ? 200 : 404, body: (body ?? Buffer.alloc(0)).toString('base64'),
        responseHeaders: [{ name: 'Content-Type', value: TYPES[extname(file)] ?? 'application/octet-stream' }, { name: 'Content-Security-Policy', value: CSP }] }, sessionId)
    }
    if (method === 'Target.attachedToTarget') {
      if (p.targetInfo.type === 'worker') workers.add(p.sessionId)
      await watch(p.sessionId, p.targetInfo.type !== 'worker')
      return send('Runtime.runIfWaitingForDebugger', {}, p.sessionId)
    }
    if (method === 'Target.detachedFromTarget') workers.delete(p.sessionId)
    if (method === 'Runtime.exceptionThrown') problems.push(p.exceptionDetails.exception?.description ?? p.exceptionDetails.text)
    if (method === 'Runtime.consoleAPICalled' && (p.type === 'error' || p.type === 'warning')) problems.push(p.args.map(a => a.value ?? a.description).join(' '))
    if (method === 'Log.entryAdded' && p.entry.level === 'error') problems.push(p.entry.text)
    if (method === 'Runtime.bindingCalled') {
      const { id, cmd, args } = JSON.parse(p.payload)
      let ok = true, value
      try {
        if (cmd !== 'ask') throw { code: 'BAD_REQUEST', retryable: false }
        value = await bridge.ask(args.op, args.args)
      } catch (e) { ok = false; value = e }
      await send('Runtime.evaluate', { expression: `__answer(${id}, ${ok}, ${JSON.stringify(value)})` }, sessionId)
    }
  }
  const { targetInfos } = await send('Target.getTargets')
  const { sessionId: tab } = await send('Target.attachToTarget', { targetId: targetInfos.find(t => t.type === 'page').targetId, flatten: true })
  await watch(tab, true)
  await send('Page.enable', {}, tab)
  await send('Log.enable', {}, tab)
  await send('Runtime.addBinding', { name: '__host' }, tab)
  await send('Page.addScriptToEvaluateOnNewDocument', { source: PRELUDE }, tab)

  const run = async (expression, session = tab) => {
    const r = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true, generatePreview: true }, session)
    if (r.exceptionDetails) throw new Error([r.exceptionDetails.exception?.description ?? r.exceptionDetails.text, ...(r.exceptionDetails.exception?.preview?.properties ?? []).map(p => p.name + '=' + p.value)].join(' '))
    return r.result.value
  }
  const until = async (expression, ms = 15000) => {
    for (const end = Date.now() + ms; Date.now() < end; await sleep(60)) if (await run(expression)) return true
    throw new Error('did not happen: ' + expression)
  }
  const idle = "document.querySelector('main h1') && !document.querySelector('main [aria-busy], main[aria-busy]')"
  return {
    ask: (op, args = {}) => run(`__TAURI__.core.invoke('ask', { op: ${JSON.stringify(op)}, args: ${JSON.stringify(args)} })`),
    text: (selector, all = false) => run(all ? `[...document.querySelectorAll(${JSON.stringify(selector)})].map(e => e.textContent)` : `document.querySelector(${JSON.stringify(selector)})?.textContent ?? ''`),
    fill: (selector, value) => run(`(() => { const e = document.querySelector(${JSON.stringify(selector)}); if (e.type === 'checkbox' || e.type === 'radio') e.checked = ${JSON.stringify(value)}; else e.value = ${JSON.stringify(value)}; for (const t of ['input', 'change']) e.dispatchEvent(new Event(t, { bubbles: true })) })()`),
    run, until, outside, problems, workers, bridge, send: (m, p) => send(m, p, tab), loseGraphics: () => send('Browser.crashGpuProcess'),
    cpu: async () => (await send('SystemInfo.getProcessInfo')).processInfo.filter(p => p.type === 'renderer').reduce((sum, p) => sum + p.cpuTime, 0),
    size: (w, h) => send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile: false }, tab),
    load: async () => { await send('Page.navigate', { url: ORIGIN }, tab); await until(idle, 40000) },          // the host gives the bridge 30 s to start: with less, a busy computer looks like a defect
    press: async (text, where = 'body') => { if (!await run(`(() => { const b = [...document.querySelectorAll(${JSON.stringify(where + ' button')})].find(b => !b.disabled && b.offsetParent && b.textContent.trim() === ${JSON.stringify(text)}); b?.click(); return !!b })()`)) throw new Error('there is no button: ' + text); await sleep(80); await until(idle) },
    key: async (key, extra = {}) => { for (const type of ['keyDown', 'keyUp']) await send('Input.dispatchKeyEvent', { type, key, code: key, ...extra }, tab) },
    mouse: (type, x, y) => send('Input.dispatchMouseEvent', { type, x, y, button: type === 'mouseMoved' ? 'none' : 'left', clickCount: type === 'mouseMoved' ? 0 : 1 }, tab),
    photo: async () => Buffer.from((await send('Page.captureScreenshot', { format: 'png' }, tab)).data, 'base64'),
    version: async () => (await send('Browser.getVersion')).product,
    close: async () => {
      closing = true
      await bridge.end()
      const left = readdirSync(desk).length
      send('Browser.close').catch(() => {})
      if (await Promise.race([gone, sleep(5000).then(() => 'late')]) === 'late') edge.kill()
      await gone
      for (let k = 0; k < 10; k++) try { rmSync(own, { recursive: true, force: true }); break } catch { await sleep(300) }
      free()
      return left                                               // folders that the bridges did not remove
    },
  }
}
