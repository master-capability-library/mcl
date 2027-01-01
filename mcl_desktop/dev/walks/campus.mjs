// The four scales with the three cameras, the controls, the collections and the small map. Owner: campus.
import { covers, settle } from '../../web/src/labels.ts'
import { lookOf } from '../../web/src/look.ts'
import { arrange, BAYS, BAY_WIDTH, ROW_HEIGHT, ROW_ORDER, walk } from '../../web/src/room/layout.ts'

const SCALES = { house: 'Casa', library: 'Biblioteca', great: 'Gran biblioteca', campus: 'Campus' }, VIEWS = ['iso', 'top', 'walk'], PHOTOS = new Set(['library_iso', 'great_iso', 'great_walk', 'campus_iso', 'campus_top', 'campus_walk', 'house_walk'])
// what the room says about the picture is kept where the walk can read it
const told = (name, body) => name === 'src/views/campus.js' ? Buffer.from(body.toString().replace('marks(at) { marks = at; name() }', 'marks(at) { marks = window.__marks = at; name() }')) : body

export default async ({ window, check, note, sleep }) => {
  // --- the arithmetic, without drawing
  const many = Array.from({ length: 200 }, (_, i) => ({ slot: i % 4 === 3 ? null : i % 4, width: (i * 37 % 100) / 100, height: (i * 53 % 100) / 100, band: i % 3 })), places = arrange(many)
  const over = places.some(p => p.x + p.width / 2 > BAY_WIDTH - 0.2 + 1e-9 || places.some(q => q !== p && q.bay === p.bay && q.row === p.row && Math.abs(q.x - p.x) < (p.width + q.width) / 2))
  check('books do not touch and the ones that do not fit are counted', !over && places.length > 60 && places.length < 200, places.length)
  const floor = [{ x0: -5, x1: 5, z0: -5, z1: 5, y0: 0, y1: 0 }, { x0: -1, x1: 1, z0: -11, z1: -4.5, y0: 4, y1: 0 }], table = [{ x0: 1, y0: 0, z0: -1, x1: 3, y1: 1.3, z1: 1 }], from = { x: 0, y: 0, z: 0 }
  const wall = walk(from, 0, 40, floor, table), past = walk(from, 40, 0, floor, table), slide = walk(from, 40, 40, floor, table), up = walk(from, 0, -9, floor, table)
  check('whoever walks stops at walls and tables, slides along them and climbs stairs', wall.z <= 5 && wall.z > 4 && past.x < 1 && slide.x > 4 && slide.z > 4 && up.y > 2, JSON.stringify([wall, past, slide, up]))

  const frame = { w: 800, h: 500 }, n = (key, x, y, more = {}) => ({ key, x, y, w: 80, h: 24, rank: 2, ...more }), rect = (key, x0, y0, x1, y1) => ({ key, line: [[x0, y0], [x1, y0], [x1, y1], [x0, y1]] }), hits = (a, b) => a && b && Math.abs(a.x - b.x) < 80 && Math.abs(a.y - b.y) < 24
  const alone = settle([n('a', 400, 200)], [], [], frame).get('a'), window_ = rect('-1', 380, 180, 420, 210), lifted = settle([n('a', 400, 200)], [window_], [], frame).get('a')
  check('a name stays on its point, and leaves it only for what has to be seen', alone.dx === 0 && alone.dy === 0 && !alone.lead && !covers({ x0: lifted.x - 40, x1: lifted.x + 40, y0: lifted.y - 24, y1: lifted.y }, window_.line), JSON.stringify([alone, lifted]))
  const row = settle([n('a', 330, 200), n('b', 390, 200), n('c', 450, 200)], [], [], frame), three = ['a', 'b', 'c'].map(k => row.get(k))
  check('names in a row open to both sides instead of climbing', three.every(p => p && p.dy === 0) && three[1].dx === 0 && !hits(three[0], three[1]) && !hits(three[1], three[2]), JSON.stringify(three))
  const kept = settle([n('a', 402, 201)], [window_], [], frame, new Map([['a', { dx: 0, dy: 40 }]])).get('a'), full = rect('-1', 0, 0, 800, 500), none = settle([n('a', 400, 200), n('b', 500, 300, { rank: 0, must: true })], [full], [], frame)
  check('it stays where it was while that is free, and without room only the chosen one is left', kept.dy === 40 && none.get('a') === null && none.get('b').dy === 0, JSON.stringify([kept, [...none]]))
  const near = settle([n('a', 400, 200, { rank: 1 }), n('b', 410, 205, { rank: 0 })], [], [], frame), far = settle([n('a', 400, 200)], [rect('-1', 300, 130, 500, 230)], [], frame).get('a')
  check('the one with the focus chooses first, and one that went far has a line to its point', near.get('b').dx === 0 && near.get('b').dy === 0 && far.lead, JSON.stringify([[...near], far]))

  await window({ width: 1280, height: 760, change: told }, async w => {
    const pick = (what, value) => w.run(`(() => { const i = document.querySelector('#${what}-${value}'); if (!i.checked) i.click(); return i.checked })()`)
    const cost = async () => { await w.run("document.querySelector('.rows').focus()"); await w.key('Home'); await sleep(900); return w.run("(({ frames, calls, triangles }) => ({ frames: +frames, calls: +calls, triangles: +triangles }))(document.querySelector('.stage canvas').dataset)") }
    const names = () => w.text('.names button:not([hidden])', true), state = () => w.run("document.querySelector('.stage').dataset.state")
    const covered = () => w.run(`(() => {
      const all = [...document.querySelectorAll('.names button:not([hidden]), .stage .lens, .stage .plan, .stage .tip')].map(e => [e.className === 'lens' || e.className === 'plan' || e.className === 'tip' ? e.className : e.textContent, e.getBoundingClientRect()])
      return { names: document.querySelectorAll('.names button:not([hidden])').length, pairs: all.flatMap(([a, p], i) => all.slice(i + 1).filter(([, q]) => p.left < q.right - 1 && q.left < p.right - 1 && p.top < q.bottom - 1 && q.top < p.bottom - 1).map(([b]) => a + ' / ' + b)) }
    })()`)
    // until the picture has stopped: without a graphics card the walk of the camera takes its time
    const calmDown = async () => { for (let k = 0, was = ''; k < 12; k++) { const now = await w.run('JSON.stringify(window.__marks.at)'); if (now === was) return; was = now; await sleep(750) } }
    // names against the outlines that the room sent: windows of colours, clocks, skylights and doors, and what is of another collection; and everything that can be chosen, by its name or beside the list
    const seen = async () => {
      const { shapes, rects, frame, rest, live } = await w.run(`(() => { const f = document.querySelector('.names').getBoundingClientRect(); return { shapes: window.__marks.shapes, frame: [f.width, f.height], rest: [...document.querySelectorAll('.rest:not([hidden]) button')].map(b => b.textContent), live: [...document.querySelectorAll('.names button:not([hidden])')].map(b => b.textContent),
        rects: [...document.querySelectorAll('.names button:not([hidden])')].map(b => { const r = b.getBoundingClientRect(); return { text: b.textContent, door: b.classList.contains('door'), x0: r.left - f.left, x1: r.right - f.left, y0: r.top - f.top, y1: r.bottom - f.top } }) } })()`)
      const lines = shapes.map(s => ({ ...s, line: s.line.map(([x, y]) => [x * frame[0], y * frame[1]]) })), groupOf = text => facts.collections.find(c => c.untrusted.name === text)?.slot
      return { over: rects.flatMap(r => lines.filter(s => (s.kind === null || s.kind === 'group' && s.index !== groupOf(r.text)) && covers(r, s.line)).map(s => `${r.text} over ${s.kind ?? 'what is kept'} ${s.index}`)), kept: lines.filter(s => s.kind === null).length, there: [...live, ...rest].sort() }
    }
    const books = (await w.ask('library.books')).items, facts = await w.ask('home.summary')
    // the same shelf with the books of this library and with more: each one inside its row, none over another one, and none lost without being counted
    const bad = [], held = {}
    for (const n of [books.length, 60, 90, 120, 200, 500]) {
      const all = Array.from({ length: n }, (_, i) => books[i] ?? { id: `mcl:obs:local:otra-${i}`, slot: [0, 1, 2, null][i % 4] }).map(b => ({ slot: b.slot, ...lookOf(b.id) })), at = arrange(all)
      held[n] = at.length
      for (const p of at) if (p.bay < 0 || p.bay >= BAYS || !ROW_ORDER.includes(p.row) || p.x - p.width / 2 < 0 || p.x + p.width / 2 > BAY_WIDTH - 0.2 + 1e-9 || p.height > ROW_HEIGHT - 0.1) bad.push([n, 'out of its shelf', p])
      for (const [i, p] of at.entries()) for (const q of at.slice(i + 1)) if (p.bay === q.bay && p.row === q.row && Math.abs(p.x - q.x) < (p.width + q.width) / 2) bad.push([n, 'over another one', p, q])
      if (new Set(at.map(p => p.index)).size !== at.length || at.length < Math.min(n, 60)) bad.push([n, 'twice, or lost', at.length])
    }
    check(`the shelf holds the ${books.length} books of this library, and with up to 500 none is out of its shelf or over another one`, !bad.length && held[books.length] === books.length, JSON.stringify([held, bad.slice(0, 3)])); note('books_on_the_shelf', held)
    await w.press('Campus', 'nav'); await w.room(); await w.press('Pausar movimiento')

    const spent = {}
    for (const [scale, name] of Object.entries(SCALES)) for (const view of VIEWS) {
      await pick('camara', view); await pick('escala', scale); await w.room()
      const c = spent[`${scale}_${view}`] = await cost()
      check(`${name}, ${view}: it is drawn, under its limits`, await state() === 'ready' && c.frames > 0 && c.calls > 0 && c.calls < 300, JSON.stringify(c))
      const on = await covered(); check(`${name}, ${view}: no name is over another one or over a control`, on.names > 0 && !on.pairs.length, JSON.stringify(on))
      await calmDown(); const s = await seen(), all = [...facts.collections.map(c => c.untrusted.name), ...(scale === 'campus' ? ['Casa', 'Biblioteca', 'Gran biblioteca'] : [])].sort()
      check(`${name}, ${view}: no name covers a window of colours, a clock, a skylight, a door or another collection`, !s.over.length && (view !== 'iso' || scale === 'library' || s.kept > 0), JSON.stringify(s))
      check(`${name}, ${view}: everything that can be chosen has its name on the picture or beside the list`, JSON.stringify(s.there) === JSON.stringify(all), s.there.join())
      if (PHOTOS.has(`${scale}_${view}`)) { await sleep(500); await w.save(`${scale}_${view}`) }
      if (scale === 'house' && view === 'top') {                 // the cornice covers the books: it is said, and what it says to do can be done
        const said = await w.text('.tip'), theirs = facts.collections[1].untrusted.name
        await sleep(300); await w.save('casa_cenital')
        await w.press(theirs, '.names'); const listed = await w.text('.rows .book', true), title = await w.text('.which h3'); await w.run("document.querySelector('.rows .book').click()"); await sleep(200)
        check('from above, the house says that its books cannot be seen, and a collection by its name and a book in the list can be chosen', said.startsWith('Desde arriba los libros no se ven: elige una colección por su rótulo o un libro en la lista.') && title === theirs && listed.length === books.filter(b => b.untrusted.collection === theirs).length && await w.run("document.querySelector('.detail button').textContent") === 'Abrir ficha', JSON.stringify([said, title, listed.length]))
        await w.press('Ver todos')
      } else check(`${name}, ${view}: and nowhere else`, !(await w.text('.tip')).includes('Desde arriba'), await w.text('.tip'))
    }
    note('cost', spent)

    // a collection, by its name, and by its shelf in the scene
    await pick('camara', 'iso'); await pick('escala', 'library'); await w.room(); await sleep(900)
    const theirs = facts.collections[0].untrusted.name, own = books.filter(b => b.untrusted.collection === theirs).length
    const said = await names()
    check('the scene says the name of each collection', said.length === facts.collections.length && facts.collections.every(c => said.includes(c.untrusted.name)), said.join())
    check('and that what is in it is a group', (await w.text('.detail')).includes('Cada librero reúne una colección completa') && (await w.text('.detail')).includes('Solo el archivero que llega caminando es un agente'), await w.text('.detail'))
    const still_ = await w.run("[...document.querySelectorAll('.names button')].map(b => b.style.left + b.style.top).join()"), drawn = (await cost()).frames
    await w.run(`[...document.querySelectorAll('.names button')].find(b => b.textContent === ${JSON.stringify(theirs)}).focus()`); await sleep(400)
    check('the focus on a name says what it is of and moves no name', (await w.text('.tip')).startsWith(theirs + ', ') && await w.run("[...document.querySelectorAll('.names button')].map(b => b.style.left + b.style.top).join()") === still_, await w.text('.tip'))
    await sleep(300); await w.save('rotulo_con_foco'); check('and its shelf is framed in the picture', (await cost()).frames > drawn)
    await w.press(theirs, '.names')
    check('its name shows that collection in the list', await w.run("document.querySelectorAll('.rows .book').length") === own && (await w.text('.which h3')) === theirs, own)
    await sleep(500); await w.save('coleccion')
    await w.press('Ver todos'); check('and all of them come back', await w.run("document.querySelectorAll('.rows .book').length") === books.length)
    const other = facts.collections[1].untrusted.name
    const at = await w.run(`(() => { const r = [...document.querySelectorAll('.names button')].find(b => b.textContent === ${JSON.stringify(other)}).getBoundingClientRect(); return [r.left + r.width / 2, r.bottom + 45] })()`)
    await w.mouse('mouseMoved', ...at); await sleep(300); await w.mouse('mousePressed', ...at); await w.mouse('mouseReleased', ...at); await sleep(500)
    check('a click on its shelf does the same', await w.text('.which h3') === other, await w.text('.which h3'))
    await w.run("document.querySelector('.rows .book').click()"); await sleep(200)
    check('a book of the list keeps its collection open', await w.text('.which h3') === other && await w.run("document.querySelector('.detail button').textContent") === 'Abrir ficha')

    // the focus on the scene, by the points of the picture: outside of the canvas, on the four sides
    const sides = async () => { const [l, t, r, b] = await w.run("(() => { const r = document.querySelector('.stage').getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom] })()"), strip = async (x, y, width, height) => (await w.send('Page.captureScreenshot', { format: 'png', clip: { x, y, width, height, scale: 1 } })).data
      return [await strip(l + 40, t - 4, r - l - 80, 3), await strip(l + 40, b + 1, r - l - 80, 3), await strip(l - 4, t + 40, 3, b - t - 80), await strip(r + 1, t + 40, 3, b - t - 80)] }
    await w.run("document.querySelector('#hora').focus()"); const without = await sides()
    for (let k = 0; k < 40 && !await w.run("document.activeElement.classList.contains('view')"); k++) await w.key('Tab')
    await sleep(200); const ring = await sides()
    check('the focus on the scene is seen on its four sides', await w.run("document.activeElement.matches('.view:focus-visible')") && ring.every((s, i) => s !== without[i]), JSON.stringify([await w.run('document.activeElement.outerHTML.slice(0, 80)'), ring.map((s, i) => s !== without[i])]))
    await w.save('foco_en_la_escena')

    // the camera with the keyboard and with the hand
    const where = () => w.run("JSON.stringify([...document.querySelectorAll('.names button')].map(b => b.style.left + b.style.top))"), still = await where()
    await w.run("document.querySelector('.view').focus()"); for (const k of ['ArrowRight', 'ArrowRight', '+']) await w.key(k)
    await sleep(1200); const moved = await where()
    await w.key('0'); await sleep(1200)
    check('the keys carry the picture and zero brings it back', moved !== still && await where() === still)
    const off = () => w.run(`(() => { const f = document.querySelector('.names').getBoundingClientRect(), m = window.__marks.at; return [...document.querySelectorAll('.names .group:not([hidden])')].map(b => { const p = m.find(p => p.kind === 'group' && String(p.index) === b.dataset.slot); return [b.textContent, Math.round(parseFloat(b.style.left) - p.x * f.width), Math.round(parseFloat(b.style.top) - p.y * f.height)] }) })()`), first = await off()
    await w.run("document.querySelector('.view').focus()"); let jumps = 0; for (const k of ['ArrowLeft', 'ArrowUp', 'ArrowUp']) { await w.key(k); await sleep(500); jumps += (await off()).filter(([t, x, y]) => { const a = first.find(f => f[0] === t); return a && Math.hypot(a[1] - x, a[2] - y) > 2 }).length }
    check('while the picture is carried each name goes with its thing, without jumps', first.length > 0 && jumps === 0, JSON.stringify([first, await off()])); await w.key('0'); await sleep(1200)
    await w.mouse('mousePressed', 300, 620); for (let k = 1; k < 6; k++) await w.mouse('mouseMoved', 300 + k * 25, 620); await w.mouse('mouseReleased', 425, 620); await sleep(900)
    check('dragging carries it too, and chooses nothing', await where() !== still && await w.text('.which h3') === other)
    await w.press('Volver al encuadre'); await sleep(900); check('and the button brings it back', await where() === still)

    // buildings, the map, and what stays chosen
    await w.press('Campus', '.plan'); await w.room(); await sleep(900)
    check('the map takes to the campus and says where the person is', await w.text('.plan [aria-current]') === 'Campus' && await w.run("document.querySelector('#escala-campus').checked"))
    await w.run("[...document.querySelectorAll('.names button')].find(b => b.textContent === 'Casa').focus()"); await w.key('Enter', { text: '\r' }); await w.room()
    check('and the focus stays in the scene', await w.run("document.activeElement.classList.contains('view')"), await w.run('document.activeElement.outerHTML.slice(0, 120)'))
    check('the name of a building enters it', await w.run("document.querySelector('#escala-house').checked") && (await w.text('.campus .quiet')).includes('libros en la estantería'))
    await w.fill('.air [aria-label=Estación]', 'winter'); await w.fill('.air [aria-label=Clima]', 'snow'); await w.fill('#hora', '21'); await pick('camara', 'walk'); await pick('escala', 'campus'); await w.room(); await sleep(900)
    await w.save('campus_noche_nieve')
    await w.press('Explorar', 'nav'); await w.press('Campus', 'nav'); await w.room()
    check('coming back keeps scale, camera and air', await w.run("[document.querySelector('#escala-campus').checked, document.querySelector('#camara-walk').checked, ...[...document.querySelectorAll('.air select, #hora')].map(e => e.value)].join()") === 'true,true,winter,snow,21')
    const heavy = (await cost()).calls
    await w.press('Baja carga'); await pick('escala', 'house'); await w.room(); await pick('escala', 'campus'); await w.room(); const light = (await cost()).calls
    check('with little work there are no shadows', light < heavy, `${heavy} -> ${light}`)
    await w.press('Baja carga')

    // the walk moves, and the narrow window
    await w.run("document.querySelector('.view').focus()"); const before = await where(); await w.key('n'); await sleep(1500)
    check('the walk has more than one stop', await where() !== before)
    await w.size(860, 720); await pick('camara', 'iso'); await w.fill('.air [aria-label=Estación]', 'spring'); await w.fill('.air [aria-label=Clima]', 'clear'); await w.fill('#hora', '10'); await w.press('Tema claro'); await sleep(1500)
    const [top, low] = await w.run("['.stage', '.campus aside'].map(s => document.querySelector(s).getBoundingClientRect()).map(r => [r.top, r.bottom])")
    check('in a narrow window the scene is above and the list below, without going out', top[1] <= low[0] && await w.wide() <= 0, JSON.stringify([top, low]))
    await w.save('estrecha')
  })

  // less movement, asked in Ajustes or by the system: nothing moves by itself, and the pause has nothing to do
  await window({ width: 1000, height: 640 }, async w => {
    const frames = async () => { await w.run("document.querySelector('.rows').focus()"); await w.key('Home'); await sleep(900); return Number(await w.run("document.querySelector('.stage canvas').dataset.frames")) }
    const paused = () => w.run("[...document.querySelectorAll('.toggle')].find(b => b.textContent === 'Pausar movimiento').disabled")
    const rest = async () => { await w.press('Campus', 'nav'); await w.room(); await frames(); const a = await frames(); await sleep(2000); return [a, await frames()] }
    const calm = async on => { await w.press('Ajustes'); await w.run(`(() => { const i = document.querySelector('[name=calm]'); if (i.checked !== ${on}) i.click() })()`) }
    await w.press('Campus', 'nav'); await w.room(); await w.run("document.querySelector('#escala-campus').click()"); await w.room()
    const [a, b] = await rest()
    check('the campus moves by itself when nobody asked for less', b - a >= 2 && !await paused(), `${a} -> ${b}`)
    await calm(true); const [c, d] = await rest()
    check('with less movement chosen in Ajustes, the campus is still', d - c <= 1 && await paused(), `${c} -> ${d}`)
    await calm(false); await w.send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] })
    const [e, f] = await rest()
    check('and also with less movement asked by the system', f - e <= 1 && await paused(), `${e} -> ${f}`)
  })
}
