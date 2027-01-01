// Agents that ask while the campus is on the screen: who comes in, what comes out of the shelves, what the words say and how it rests again. Owner: campus.
//
// Everything is asked by a real client of MCP to the real server of MCL, about the library that example.py makes: the same invented records as the
// ones of the window, and one more that the window does not have. Only what nobody can ask for on purpose (an answer that never comes, a notice that cannot be read) is INVENTED
// here, at the door of the bridge, and the names of those checks say it.
import { spawn, spawnSync } from 'node:child_process'
import { mkdtempSync, readdirSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..', '..'), PYTHON = process.env.MCL_PYTHON ?? 'python', { SYSTEMROOT, PATH } = process.env
const SCALES = { house: 'casa', library: 'biblioteca', great: 'gran_biblioteca', campus: 'campus' }
const EXTRA = `import sys
sys.path.insert(0, sys.argv[1])
from pathlib import Path
from mcl_desktop.bridge.fixtures import library as l
l._bring(sys.argv[2], l._write(Path(sys.argv[3]), [l.Skill('otra', 'otro-taller', 'solo-del-agente', 'solo-del-agente', 'Una capacidad inventada que la ventana no tiene.')]))`

/** The server of MCL over stdio, as any client starts it. `name`: what the client says of itself, or nothing. */
function server(library, temp, name) {
  const child = spawn(PYTHON, ['-I', '-B', join(ROOT, 'mcl_mcp', 'run.py')], { env: { SYSTEMROOT, PATH, TEMP: temp, TMP: temp, MCL_DB: library, MCL_ACTIVITY: 'live' }, stdio: ['pipe', 'pipe', 'ignore'], windowsHide: true }), wait = new Map()
  const about = { 'io.modelcontextprotocol/protocolVersion': '2026-07-28', 'io.modelcontextprotocol/clientCapabilities': {}, ...(name ? { 'io.modelcontextprotocol/clientInfo': { name, version: '1' } } : {}) }
  let rest = '', id = 0
  child.stdout.setEncoding('utf8')
  child.stdout.on('data', d => { const parts = (rest + d).split('\n'); rest = parts.pop(); for (const p of parts) { const m = JSON.parse(p); wait.get(m.id)?.(m); wait.delete(m.id) } })
  const gone = new Promise(r => child.on('close', r))
  return {
    call: (tool, args) => { child.stdin.write(JSON.stringify({ jsonrpc: '2.0', id: ++id, method: 'tools/call', params: { name: tool, arguments: args, _meta: about } }) + '\n'); return new Promise(r => wait.set(id, m => r(m.result ?? m))) },
    end: () => { child.stdin.end(); return gone },
  }
}

/** visits.ts with its clock moved by hand, in the page and without drawing. Stories in any order, with changes of place; and how near everybody passes. */
const NUMBERS = async () => {
  const [{ Visits }, { Kit }, { PLACES, raise }, { figure }, { Group }] = await Promise.all(['/src/room/visits.js', '/src/room/kit.js', '/src/room/places.js', '/src/room/figures.js', '/vendor/three.module.js'].map(f => import(f)))
  const N = 38, books = Array.from({ length: N }, (_, i) => ({ slot: i % 3, width: i * 37 % 100 / 100, height: i * 53 % 100 / 100, band: i % 3 })), names = Object.keys(PLACES), kits = Object.fromEntries(names.map(n => { const k = new Kit(books); raise(k, PLACES[n]); return [n, k] }))
  let seed = 7
  const any = n => { seed = Math.imul(seed ^ seed >>> 15, 0x2c1b3c6d) + 0x9e3779b9 | 0; return Math.floor(((seed ^ seed >>> 13) >>> 0) / 4294967296 * n) }
  const up = (v, name) => { const kit = kits[name], folk = kit.folk.map(p => { const f = figure(p.kind, p.seed); f.group.rotation.y = p.turn; return f }), world = new Group(); v.settle(kit, PLACES[name], folk, world); return { kit, folk, world, size: PLACES[name].visit.size } }
  const say = (who, did) => { const i = any(N), some = did === 'desk' ? [i, (i + 1) % N] : did === 'book' ? [i] : []; return { who, did, books: some, slots: some.map(k => books[k].slot) } }
  const lit = v => Object.values(v.lit).reduce((n, s) => n + s.size, 0), rests = (v, s) => !v.busy && !lit(v) && !s.world.children.length && s.folk.every((f, i) => Math.abs(f.group.rotation.y - s.kit.folk[i].turn) < 1e-9 || s.kit.folk[i].kind !== 'librarian')
  const quiet = (v, jump = false) => { for (let t = 0; v.busy && t < 200; t += 0.1) v.step(0.1, jump) }
  const stay = [], unasked = []
  let stories = 0
  // the two that a person found: the place changes while somebody walks, and the end comes on the way out
  for (const from of names) {
    for (let t = 0.25; t < 30; t += 0.75) for (const to of names) { const v = new Visits(); let s = up(v, from); v.hear(say(1, 'ask')); v.hear(say(1, 'desk')); for (let k = 0; k < t; k += 0.05) v.step(0.05, false); s = up(v, to); v.hear(say(1, 'left')); quiet(v); stories++; if (!rests(v, s)) stay.push([from, to, t]) }
    for (const did of ['desk', 'book']) for (let t = 0; t < 40; t += 0.25) { const v = new Visits(), s = up(v, from); v.hear(say(1, did)); for (let k = 0; k < t; k += 0.05) v.step(0.05, false); v.hear(say(1, 'left')); quiet(v); stories++; if (!rests(v, s)) stay.push([from, did, t]) }
  }
  for (let n = 0; n < 600; n++) {
    const v = new Visits(); let s = up(v, names[n % 4])
    for (let k = 1 + any(12); k > 0; k--) {
      if (any(7) === 0) s = up(v, names[any(4)])
      for (let j = 1 + any(3); j > 0; j--) v.hear(say(1 + any(4), ['ask', 'look', 'desk', 'book', 'left'][any(5)]))
      for (let t = any(90); t > 0; t--) v.step(0.1, n % 5 === 0)
    }
    quiet(v, n % 5 === 0); stories++
    if (!rests(v, s)) stay.push(['any order', n])
  }
  // a question alone never lights anything, and who gets no answer goes. A visitor waits 60 s with the librarian, and they take turns to walk:
  // the last of three leaves the campus at 75 s, the longest of the four places. With 100 s, whoever is still there is there for ever
  for (const name of names) { const v = new Visits(); up(v, name); v.hear(say(1, 'ask')); v.hear(say(2, 'look')); for (let t = 0; t < 100; t += 0.1) { v.step(0.1, false); if (lit(v)) unasked.push(name) } if (v.busy) stay.push([name, 'without an answer']) }
  const away = (x, z, s) => Math.hypot(Math.max(s.x0 - x, 0, x - s.x1), Math.max(s.z0 - z, 0, z - s.z1)), near = {}
  for (const name of names) {
    const v = new Visits(), s = up(v, name), m = near[name] = { body: 0.36 * s.size, furniture: 9, person: 9, visitor: 9, most: 0 }
    for (let round = 0; round < 24; round++) {
      for (const who of [1, 2, 3, 4]) { for (const did of ['ask', 'desk', 'look', 'book']) v.hear(say(who, did)); if (round % 6 === 5) v.hear(say(who, 'left')) }
      for (let t = 0; t < 14; t += 0.05) {
        v.step(0.05, false)
        const all = v.list.filter(o => o.figure.group.visible).map(o => ({ x: o.figure.group.position.x, z: o.figure.group.position.z, y: o.feet.y }))
        m.most = Math.max(m.most, all.length)
        all.forEach((a, i) => {
          for (const q of s.kit.solids) if (q.y0 < a.y + 2 && q.y1 > a.y + 0.35) m.furniture = Math.min(m.furniture, away(a.x, a.z, q))
          for (const p of s.kit.folk) if (Math.abs(p.y - a.y) < 2) m.person = Math.min(m.person, Math.hypot(p.x - a.x, p.z - a.z))
          for (const b of all.slice(i + 1)) m.visitor = Math.min(m.visitor, Math.hypot(b.x - a.x, b.z - a.z))
        })
      }
    }
  }
  return { stories, stay, unasked, near }
}

export default async ({ window, check, note, sleep }) => {
  const own = mkdtempSync(join(tmpdir(), 'mcl-walk-')), library = spawnSync(PYTHON, ['-B', join(ROOT, 'mcl_desktop', 'example.py'), join(own, 'copy')], { encoding: 'utf8', windowsHide: true }).stdout.trim()
  const more = spawnSync(PYTHON, ['-B', '-c', EXTRA, ROOT, library, join(own, 'more')], { encoding: 'utf8', windowsHide: true })
  check('the library of the agent has one record that the window does not have', more.status === 0, more.stderr)

  /** What a window has for these walks. The room says how many visitors are in, how many books or collections are lit and how many are opened, each time that it is asked something. */
  const tools = w => {
    const said = () => w.run("document.querySelector('.agents').hidden ? '' : document.querySelector('.agents').innerText")
    const room = async () => { await w.run("document.querySelector('#hora').dispatchEvent(new Event('input'))"); await sleep(110); return w.run("(d => ({ guests: +d.guests, lit: +d.lit, opened: +d.opened, frames: +d.frames }))(document.querySelector('.stage canvas').dataset)") }
    const until = async (what, test, seconds = 90) => { const seen = []; for (const end = Date.now() + seconds * 1000; Date.now() < end; await sleep(90)) { const now = await what(); if (JSON.stringify(now) !== JSON.stringify(seen.at(-1))) seen.push(now); if (test(now)) return { ok: true, now, seen } } return { ok: false, now: seen.at(-1), seen } }
    return { said, room, until, campus: async (scale = 'house') => { await w.press('Campus', 'nav'); await w.room(); if (scale !== 'house') { await w.run(`document.querySelector('#escala-${scale}').click()`); await w.room() } },
      told: (text, seconds = 12) => until(said, t => t.includes(text), seconds), rest: () => until(room, r => r.guests === 0 && r.lit === 0 && r.opened === 0, 120), agent: name => server(library, w.bridge.folder, name),
      // the answers of the bridge, invented from now on
      invent: () => { const real = w.bridge.ask.bind(w.bridge), next = []; w.bridge.ask = (op, args) => op === 'activity.watch' ? Promise.resolve(next.shift() ?? { events: [], dropped: 0 }) : real(op, args); return { say: (events, dropped = 0) => next.push({ events, dropped }), stop: () => { w.bridge.ask = real } } } }
  }
  const light = async w => { await w.press('Tema claro'); await sleep(300) }

  try {
    // --- one agent, in each place and in both themes
    for (const theme of ['dark', 'light']) await window({ width: 1600, height: 900 }, async w => {
      const { said, room, until, campus, told, rest, agent } = tools(w)
      if (theme === 'light') await light(w)
      await campus()
      const before = await room()
      check(`${theme}: without agents nobody is in, nothing is lit and nothing is said`, before.guests + before.lit + before.opened === 0 && await said() === '', JSON.stringify(before))
      if (theme === 'dark') {
        const n = await w.run(`(${NUMBERS})()`)
        note('visits', { stories: n.stories, near: n.near })
        check('in any order of notices and changes of place, everybody goes and the room is as it was', !n.stay.length, JSON.stringify(n.stay.slice(0, 5)))
        check('a question alone lights nothing', !n.unasked.length, n.unasked.join())
        check('nobody walks through furniture, a person or another visitor, with as many as there can be', Object.values(n.near).every(m => m.furniture > m.body && m.person > 0.8 && m.visitor > 1 && m.most >= 2), JSON.stringify(n.near))
      }
      for (const [scale, file] of Object.entries(SCALES)) {
        if (scale !== 'house') { await w.run(`document.querySelector('#escala-${scale}').click()`); await w.room() }
        await sleep(900); await w.save(`${theme}_${file}_1_reposo`)
        const s = agent('agente-de-prueba'), found = await s.call('mcl_search', { query: 'citas' }), items = found.structuredContent.items, books = await w.ask('library.books'), slots = new Set(items.map(i => books.items.find(b => b.id === i.id).slot))
        const first = await told(`buscó y recibió ${items.length} registros`)
        check(`${theme}, ${scale}: the search is told with the records of its answer and the name that the program declares`, items.length > 1 && first.ok && /Agente \d+, que dice ser «agente-de-prueba», buscó/.test(first.now), first.now)
        const comes = await until(room, r => r.lit > 0), want = scale === 'house' ? items.length : slots.size
        check(`${theme}, ${scale}: somebody comes in first, and only then the ${scale === 'house' ? 'books' : 'collections'} of the answer come out`, comes.ok && comes.seen.some(r => r.guests === 1 && r.lit === 0) && comes.now.lit === want && comes.now.opened === 0, JSON.stringify([want, comes.seen]))
        await sleep(700); await w.save(`${theme}_${file}_2_resultados`)
        await s.call('mcl_get_observation', { id: items[1].id })
        const opened = await told('abrió «'), there = await until(room, r => r.opened === 1)
        check(`${theme}, ${scale}: the exact record is told, and the visitor goes to it`, opened.ok && there.ok && there.now.guests === 1, JSON.stringify([opened.now, there.seen]))
        await sleep(700); await w.save(`${theme}_${file}_3_registro`)
        const code = await s.end(), over = await told('terminó.'), empty = await rest()
        check(`${theme}, ${scale}: the end is told, and nobody and nothing is left`, code === 0 && over.ok && /«agente-de-prueba», terminó/.test(over.now) && empty.ok, JSON.stringify([over.now, empty.seen.slice(-3)]))
      }
      await w.run("document.querySelector('#escala-house').click()"); await w.room(); await sleep(900); await w.save(`${theme}_casa_4_otra_vez_en_reposo`)
      if (theme === 'dark') { check('after a while without questions the words go away', (await until(said, t => t === '', 40)).ok, await said()); check('and the page has not moved to one side', await w.wide() <= 0) }
    })

    // --- two at once, a program that does not say its name, a record that the window does not have, a question that fails; and the place changes while somebody walks
    await window({ width: 1280, height: 800 }, async w => {
      const { said, room, until, campus, told, rest, agent } = tools(w)
      await campus()
      const one = agent('claude-code'), two = agent()
      await Promise.all([one.call('mcl_search', { query: 'citas' }), two.call('mcl_search', { query: 'notas' })])
      const both = await until(said, t => /«claude-code», buscó/.test(t) && /que no dice quién es, buscó/.test(t), 12)
      check('two at once are two agents: one says who it is and the other one does not', both.ok && new Set(both.now.match(/Agente \d+/g)).size === 2, both.now)
      check('and there are two visitors', (await until(room, r => r.guests === 2 && r.lit > 0)).ok)
      await sleep(1500); await w.save('dos_agentes')
      const other = (await two.call('mcl_search', { query: 'solo-del-agente' })).structuredContent.items, elsewhere = await told('1 registro no está en esta biblioteca')
      check('a record that this window does not have is counted, and no book is made up', other.length === 1 && elsewhere.ok && !elsewhere.now.includes('solo-del-agente'), elsewhere.now)
      await two.call('mcl_get_observation', { id: other[0].id })
      check('nor when it is opened', (await told('consultó un registro. 1 registro no está')).ok, await said())
      await one.call('mcl_get_observation', { id: 'mcl:obs:local:no-existe' })
      check('a question that fails is told as that', (await told('hizo una consulta que MCL no pudo responder')).ok, await said())
      const none = await until(room, r => r.guests === 2 && r.lit === 0 && r.opened === 0)
      check('and with those answers nothing is lit', none.ok, JSON.stringify(none.seen.slice(-3)))
      await one.call('mcl_search', { query: 'notas' })
      await until(room, r => r.lit > 0)
      const again = one.call('mcl_search', { query: 'citas' }); await again; await sleep(1700)
      for (const scale of ['library', 'campus', 'house']) { await w.run(`document.querySelector('#escala-${scale}').click()`); await w.room(); await sleep(500) }
      await one.end(); await two.end()
      const empty = await rest()
      check('changing the place while they walk, and ending while they go out, leaves nobody', empty.ok, JSON.stringify(empty.seen.slice(-4)))
    })

    // --- INVENTED notices, given instead of the ones of the bridge
    await window({ width: 1280, height: 800 }, async w => {
      const { said, room, until, campus, told, rest, invent } = tools(w), e = (state, did, more = {}) => ({ agent: 1, state, did, ok: true, books: [], elsewhere: 0, untrusted: { client: 'cortado' }, ...more })
      await campus()
      const books = (await w.ask('library.books')).items, feed = invent()
      feed.say([e('asked', 'search')])
      const asks = await told('está buscando'), inside = await until(room, r => r.guests === 1, 20)
      check('invented notices: a question is told as a question', asks.ok && asks.now.includes('Agente 1, que dice ser «cortado», está buscando…') && inside.ok, asks.now)
      await sleep(1200); await w.save('pregunta_sin_respuesta')
      const lost = await until(async () => [await said(), (await room()).lit], ([t]) => t.includes('aquí no llegó la respuesta'), 25), empty = await rest()
      check('invented notices: without an answer it says so, lights nothing and the visitor goes', lost.ok && [...lost.seen.map(s => s[1]), ...empty.seen.map(r => r.lit)].every(n => n === 0) && empty.ok && !/recibió \d|terminó|no pudo/.test(await said()), JSON.stringify([lost.now, empty.seen.slice(-2)]))
      feed.say([e('asked', 'record'), e('answered', 'record', { books: [books[4]] }), e('asked', 'search'), e('left', 'left', { untrusted: {} })])
      const cut = await told('terminó, y aquí no llegó la respuesta')
      check('invented notices: an agent that ends in the middle of a question is told as that, with the name that it had', cut.ok && cut.now.includes('«cortado», terminó') && cut.now.includes('abrió «'), cut.now)
      check('invented notices: and it goes', (await until(room, r => r.guests === 1)).ok && (await rest()).ok)
      feed.say([e('answered', 'search', { agent: 2, books: books.slice(0, 2), untrusted: {} })], 3)
      const late = await until(room, r => r.lit === 2)
      check('invented notices: an answer whose question was not heard is shown, and what could not be read is counted', late.ok && late.seen.some(r => r.guests === 1 && r.lit === 0) && /Agente 2, que no dice quién es, buscó y recibió 2 registros/.test(await said()) && (await said()).includes('3 avisos no se pudieron leer'), JSON.stringify([late.seen, await said()]))
      feed.say([e('left', 'left', { agent: 2, untrusted: {} })]); await until(room, r => r.lit === 0); feed.say([e('left', 'left', { agent: 2, untrusted: {} })])
      check('invented notices: the end told twice, the second time on the way out, leaves nobody', (await rest()).ok)
      feed.stop()
    })

    // --- turned off, with little work, and paused: the same picture before and after
    await window({ width: 1280, height: 800 }, async w => {
      const { said, room, until, campus, told, rest, agent } = tools(w), asked = {}, real = w.bridge.ask.bind(w.bridge)
      w.bridge.ask = (op, args) => { asked[op] = (asked[op] ?? 0) + 1; return real(op, args) }
      await campus()
      await until(async () => asked['activity.watch'] ?? 0, n => n > 1, 10)
      const window_ = readdirSync(w.bridge.folder).find(n => n.startsWith('mcl-desktop-')), left = () => readdirSync(join(w.bridge.folder, window_, 'activity')), watched = left()
      await w.press('Ver agentes'); await sleep(1300)
      const off = asked['activity.watch'], s = agent('claude-code'), found = (await s.call('mcl_search', { query: 'citas' })).structuredContent.items
      await sleep(4000); const still = await room()
      check('turned off, the bridge is not asked, the server writes nothing, nobody comes in and nothing is said', watched.includes('watched') && asked['activity.watch'] === off && asked['activity.rest'] === 1 && !left().length && still.guests === 0 && still.lit === 0 && await said() === '' && await w.run("[...document.querySelectorAll('.toggle')].find(b => b.textContent === 'Ver agentes').getAttribute('aria-pressed')") === 'false', JSON.stringify([watched, asked, left(), still]))
      await w.press('Ver agentes'); await sleep(2500)
      check('turned on again, what was asked meanwhile is not told as if it were now', await said() === '' && (await room()).guests === 0, await said())
      await w.press('Baja carga'); await sleep(900)
      await s.call('mcl_search', { query: 'citas' })
      const low = await until(room, r => r.lit > 0, 30)
      check('with little work the books come out all the same', low.ok && low.now.lit === found.length && (await said()).includes('buscó y recibió'), JSON.stringify(low.seen))
      await w.save('baja_carga')
      await s.call('mcl_get_observation', { id: found[0].id }); check('and the exact one', (await until(room, r => r.opened === 1, 30)).ok)
      await s.end(); const empty = await rest(); await sleep(600)
      const a = await room(); await sleep(2500); const b = await room()
      check('and then nobody is left and the room does not draw by itself', empty.ok && b.frames - a.frames <= 2, `${a.frames} -> ${b.frames}`)
      await w.press('Baja carga'); await w.press('Pausar movimiento'); await sleep(900)
      const [x, y, width, height] = await w.run("(() => { const r = document.querySelector('.stage').getBoundingClientRect(); return [r.left, r.top, r.width, r.height] })()"), photo = async () => (await w.send('Page.captureScreenshot', { format: 'png', clip: { x, y, width, height, scale: 1 } })).data
      await room(); await sleep(500); const was = await photo(), same = []
      await w.save('pausa_antes')
      for (const query of ['citas', 'notas', 'citas']) {        // more than once: a shadow that stayed a little out of its place was only seen some of the times
        const t = agent('claude-code'); await t.call('mcl_search', { query }); await until(room, r => r.lit > 0, 30); await sleep(500); const during = await photo()
        await t.end(); const gone = await rest(); await sleep(1200); const after = await photo()
        same.push([gone.ok, during !== was, after === was])
      }
      await w.save('pausa_despues')
      check('paused, the picture after each visit is the same one as before, point by point', same.every(s => s.every(Boolean)), JSON.stringify(same))
    })

    // --- without the graphics, the words still tell it
    await window({ width: 1000, height: 720, webgl: false, expected: true }, async w => {
      const { said, told, agent } = tools(w)
      await w.press('Campus', 'nav'); await w.until("document.querySelector('.stage')?.dataset.state === 'failed'", 30000)
      const s = agent('claude-code'); await s.call('mcl_search', { query: 'citas' })
      const first = await told('buscó y recibió'); await s.end()
      check('without the room, the words tell the same', first.ok && (await told('terminó')).ok && await w.run("document.querySelector('.agents [aria-live=polite]').children.length") > 0, await said())
      await w.save('sin_sala')
    })
  } finally { rmSync(own, { recursive: true, force: true }) }
}
