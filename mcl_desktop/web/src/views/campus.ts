// Campus: one place at a time, from a room to the whole campus, and beside it the same books as a list. Owner: campus.
import { ask } from '../bridge.js'
import { button, h, s } from '../dom.js'
import type { Page, Route, Shell } from '../page.js'
import { Room, type Failure, type Marks } from '../room/client.js'
import { GREAT, HOUSE, LIBRARY, PLAZA, POND, SITE, type Block } from '../room/layout.js'
import { SCALES, type Choice, type Kind, type Scale, type View } from '../room/messages.js'
import { settle, type Put } from '../labels.js'
import { grouped, shelf } from '../shelf.js'
import type { Books, Collection } from '../types.js'
import { choice, page, swatch, title } from '../ui.js'
import { kindOf, plural, version } from '../words.js'
import { activity, asked } from './activity.js'

const WHY: Record<Failure, string> = {
  NO_WEBGL: 'Este equipo no pudo iniciar los gráficos 3D.', CONTEXT_LOST: 'El sistema retiró los gráficos 3D.', INTERNAL: 'La sala tuvo un error.',
  NOT_LOADED: 'No se pudo cargar la sala.', NO_ANSWER: 'La sala dejó de responder.' }
const NAMES: Record<Scale, string> = { house: 'Casa', library: 'Biblioteca', great: 'Gran biblioteca', campus: 'Campus' }
const ABOUT: Record<Scale, string> = {
  house: 'Cada libro representa un registro de tu biblioteca. Elige uno para leer de qué trata.',
  library: 'Cada librero reúne una colección completa. Elige un librero, no un libro, para ver sus registros en la lista.',
  great: 'Cada librero reúne una colección completa, y las mismas están en la planta baja y en la galería. Elige un librero de cualquiera de las dos para ver sus registros en la lista.',
  campus: 'Elige un edificio para entrar o un puesto para ver su colección.' }
const DECOR: Record<Scale, string> = {
  house: 'Los muebles y los personajes son decorativos.',
  library: 'Los lomos no son registros. Los muebles y los personajes son decorativos.',
  great: 'Los lomos no son registros. Los muebles y los personajes son decorativos.',
  campus: 'Los lomos no son registros. Los personajes son decorativos.' }
/** The only one that is not decoration, and when it comes. */
const AGENTS = 'Solo el archivero que llega caminando es un agente: aparece cuando uno real consulta por MCP.'
/** What is chosen in each place, in the line below the scene. */
const PICK: Record<Scale, string> = { house: 'Elige un libro o una colección.', library: 'Elige un librero.', great: 'Elige un librero.', campus: 'Elige un edificio o un puesto.' }
const FROM_ABOVE = 'Desde arriba los libros no se ven: elige una colección por su rótulo o un libro en la lista.'       // in the house: the cornice of the bookcase covers them
const VIEWS: [View, string][] = [['iso', 'Isométrica'], ['top', 'Cenital'], ['walk', 'Inmersiva']]
const HOW: Record<View, string> = {
  iso: 'Arrastra para desplazarte; la rueda acerca.', top: 'Arrastra para desplazarte; la rueda acerca.',
  walk: 'Arrastra para mirar; la rueda y las flechas avanzan.' }
const SEASONS: [string, string][] = [['spring', 'Primavera'], ['summer', 'Verano'], ['autumn', 'Otoño'], ['winter', 'Invierno']]
const WEATHERS: [string, string][] = [['clear', 'Despejado'], ['cloudy', 'Nublado'], ['rain', 'Lluvia'], ['snow', 'Nieve'], ['fog', 'Niebla']]
const clock = (hour: number) => `${hour}:00`

/** What the person chose stays while the window is open, and is not written anywhere. Without a chosen hour it is dusk in the dark theme and morning in the light one. */
const kept: Pick<Choice, 'scale' | 'view' | 'season' | 'weather' | 'paused'> & { hour: number | null; agents: boolean } = { scale: 'house', view: 'iso', season: 'autumn', weather: 'clear', paused: false, hour: null, agents: true }

/** A few choices of which one is on: radio buttons, so arrows move between them. */
function pick<T extends string>(name: string, list: [T, string][], now: T, on: (value: T) => void) {
  const inputs = list.map(([value]) => { const i = h('input', { type: 'radio', name, value, id: `${name}-${value}`, ...(value === now ? { checked: '' } : {}) }); i.addEventListener('change', () => on(value)); return i })
  return { set(value: T) { for (const i of inputs) i.checked = i.value === value }, parts: list.map(([value, text], k) => h('span', { class: 'one' }, inputs[k], h('label', { for: `${name}-${value}` }, text))) }
}

/** The campus from above, drawn with the numbers of its plan. The names on it are buttons. */
function plan(go: (to: Scale) => void) {
  const { w, d } = SITE, scale = 10, at = (n: number) => String(Math.round(n * scale) / scale)
  const block = (b: Block, name: string) => s('g', { 'data-at': name }, s('rect', { x: at(b.x - b.w / 2), y: at(b.z - b.d / 2), width: at(b.w), height: at(b.d) }))
  const tree = (x: number, z: number, r = 2) => s('circle', { class: 'tree', cx: String(x), cy: String(z), r: String(r) })
  const drawing = s('svg', { viewBox: `${-w / 2} ${-d / 2} ${w} ${d}`, 'aria-hidden': 'true' },
    s('g', { class: 'ways' }, s('rect', { x: at(GREAT.x - 3.5), y: '-6', width: '7', height: '46' }), s('rect', { x: '-28', y: '12.6', width: '78', height: '6' }), s('rect', { x: at(LIBRARY.x - 3), y: '-10', width: '6', height: '26' }), s('rect', { x: at(HOUSE.x), y: '19.5', width: '16', height: '3.4' })),
    s('g', { 'data-at': 'campus' }, s('circle', { cx: String(PLAZA.x), cy: String(PLAZA.z), r: String(PLAZA.r) }), s('circle', { class: 'water', cx: String(PLAZA.x), cy: String(PLAZA.z), r: '3.4' })),
    s('rect', { class: 'water', x: String(POND.x - POND.w / 2), y: String(POND.z - POND.d / 2), width: String(POND.w), height: String(POND.d), rx: '1' }),
    ...[[-46, -36], [-46, -4], [14, -33], [32, 33], [40, 27], [47, 36], [46, 6], [4, 1], [19, 1], [2, 25]].map(([x, z]) => tree(x, z)), block(GREAT, 'great'), block(LIBRARY, 'library'), block(HOUSE, 'house'))
  const names = new Map(SCALES.map(n => [n, button(NAMES[n], () => go(n), { 'data-at': n })]))
  const element = h('div', { class: 'plan', role: 'group', 'aria-label': 'Mapa del campus' }, drawing, ...names.values())
  return { element, set(now: Scale) { element.dataset.now = now; for (const [n, b] of names) n === now ? b.setAttribute('aria-current', 'true') : b.removeAttribute('aria-current') } }
}

export async function open(shell: Shell, route: Route): Promise<Page> {
  const got = await ask<Books>('library.books'), all = grouped(got.items), census = await ask<{ records: number; collections: Collection[]; without_collection: number }>('home.summary')
  const hour = () => kept.hour ?? (shell.theme() === 'dark' ? 19 : 10)
  let room: Room | null = null, now = -1, filter = -1, marks: Marks = { at: [], shapes: [] }

  // The collections, by their colour; the ones without a colour of their own are together, as in the rest of the window.
  const groups = [0, 1, 2, 3].map(slot => {
    const mine = census.collections.filter(c => (c.slot ?? 3) === slot), loose = slot === 3 ? census.without_collection : 0
    return { slot, records: mine.reduce((n, c) => n + c.records, loose), name: slot < 3 ? mine[0]?.untrusted.name || 'Sin nombre' : mine.length === 1 && !loose ? mine[0].untrusted.name || 'Sin nombre' : 'Otras colecciones', books: all.flatMap((b, i) => (b.slot ?? 3) === slot ? [i] : []) }
  })

  const spare = groups.some(g => !g.records)                     // there is a bookcase without a collection
  const stage = h('div', { class: 'stage' }), detail = h('div', { class: 'detail', 'aria-live': 'polite' }), tip = h('p', { class: 'tip' }), count = h('p', { class: 'quiet' })
  const heading = h('div', { class: 'which' }), rows = h('div', { class: 'list' }), names = h('div', { class: 'names' })
  let list = { indexes: all.map((_, i) => i), shelf: null as unknown as ReturnType<typeof shelf> }

  const open_ = (i: number) => shell.go({ view: 'card', id: all[i].id, from: { view: 'campus', at: all[i].id } })
  function fill(slot: number) {                                  // the list: all the books, or the ones of a collection
    filter = slot
    const indexes = slot < 0 ? all.map((_, i) => i) : groups[slot].books
    list = { indexes, shelf: shelf(indexes.map(i => all[i]), slot < 0 ? 'Libros de la biblioteca' : `Libros de ${groups[slot].name}`, k => choose(indexes[k], false), k => open_(indexes[k]), 'rows') }
    rows.replaceChildren(list.shelf.element)
    heading.replaceChildren(h('h3', {}, slot < 0 ? 'Todos los libros' : groups[slot].name), ...(slot < 0 ? [] : [button('Ver todos', () => { fill(-1); room?.group(-1); about(); list.shelf.element.focus() }, { class: 'link' })]))
    name()
  }

  function choose(i: number, fromRoom: boolean) {
    now = i
    const b = all[i]
    if (filter >= 0 && (b.slot ?? 3) !== filter) fill(-1)
    if (fromRoom) list.shelf.select(list.indexes.indexOf(i), true)
    room?.select(i)
    detail.replaceChildren(h('h2', {}, b.untrusted.name || 'Sin nombre'), h('p', { class: 'quiet' }, swatch(b.slot), ` ${kindOf(b)}, ${b.untrusted.collection ?? 'Sin colección'}, ${version(b.declared_ref)}`),
      h('p', {}, b.untrusted.summary || 'Su autor no escribió una descripción.'), button('Abrir ficha', () => open_(i), { class: 'main' }))
  }
  function collect(slot: number) {                               // a collection was chosen, in the scene or by its name
    const g = groups[slot]
    now = -1
    fill(slot)
    room?.group(slot)
    detail.replaceChildren(h('h2', {}, g.name), h('p', { class: 'quiet' }, swatch(slot < 3 ? slot : null), ` ${plural(g.records, 'registro', 'registros')} en esta colección`),
      h('p', {}, g.books.length < g.records ? `La lista muestra los ${g.books.length} primeros.` : 'Están todos en la lista.'))
  }
  function about() { now = -1; detail.replaceChildren(h('h2', {}, NAMES[kept.scale]), h('p', {}, ABOUT[kept.scale]), h('p', { class: 'quiet' }, spare && (kept.scale === 'library' || kept.scale === 'great') ? DECOR[kept.scale].replace('Los muebles', 'El librero de las cajas, los muebles') : DECOR[kept.scale], kept.agents ? ` ${AGENTS}` : '')) }
  const say = () => { tip.textContent = `${kept.scale === 'house' && kept.view === 'top' ? FROM_ABOVE : PICK[kept.scale]} ${HOW[kept.view]}` }

  // --- the controls above the scene
  const scales = pick<Scale>('escala', SCALES.map(n => [n, NAMES[n]]), kept.scale, go), views = pick<View>('camara', VIEWS, kept.view, v => { kept.view = v; framed = true; step(); say(); room?.choose({ view: v }) })
  const time = h('input', { type: 'range', id: 'hora', min: '0', max: '23', step: '1', value: String(hour()), 'aria-valuetext': clock(hour()) }), said = h('output', { for: 'hora' }, clock(hour()))
  const tell = () => { time.value = String(hour()); time.setAttribute('aria-valuetext', clock(hour())); said.textContent = clock(hour()) }
  time.addEventListener('input', () => { kept.hour = Number(time.value); tell(); room?.choose({ hour: hour() }) })
  const toggle = (text: string, on: boolean, change: (on: boolean) => void) => {
    const b = button(text, () => { const to = b.getAttribute('aria-pressed') !== 'true'; b.setAttribute('aria-pressed', String(to)); change(to) }, { class: 'toggle', 'aria-pressed': String(on) });
    return b
  }
  const low = toggle('Baja carga', shell.low, on => { shell.setLow(on); room?.choose({ low: on }) }), pause = toggle('Pausar movimiento', kept.paused, on => { kept.paused = on; room?.choose({ paused: on }) })
  const guests = activity(e => room?.visit(asked(e, id => all.findIndex(b => b.id === id))))
  const agents = toggle('Ver agentes', kept.agents, on => { kept.agents = on; if (on) guests.start(); else { guests.stop(); room?.alone() } if (now < 0 && filter < 0) about() })
  agents.title = 'Muestra aquí lo que los agentes consultan en esta biblioteca por MCP. No se guarda.'
  const controls = h('div', { class: 'controls' },
    h('fieldset', { class: 'pick' }, h('legend', {}, 'Escala'), ...scales.parts), h('fieldset', { class: 'pick' }, h('legend', {}, 'Cámara'), ...views.parts),
    h('fieldset', { class: 'air' }, h('legend', { class: 'unseen' }, 'Ambiente'), choice(SEASONS, kept.season, v => { kept.season = v as Choice['season']; room?.choose({ season: kept.season }) }, { 'aria-label': 'Estación' }),
      choice(WEATHERS, kept.weather, v => { kept.weather = v as Choice['weather']; room?.choose({ weather: kept.weather }) }, { 'aria-label': 'Clima' }), h('label', { for: 'hora' }, 'Hora'), time, said))

  // --- the scene and what is over it
  const map = plan(to => go(to)), view = h('div', { class: 'view', role: 'application', tabindex: '0' })
  const halt = (on: boolean) => { framed = true; room?.halt(on) }, zoom = (by: number) => { framed = false; room?.zoom(by) }, move = (x: number, y: number) => { framed = false; room?.move(x, y) }
  for (const e of ['pointerdown', 'wheel']) view.addEventListener(e, () => { framed = false }, { passive: true })
  const next = button('Siguiente parada', () => halt(true)), lens = h('div', { class: 'lens' }, next, button('−', () => zoom(1 / 1.35), { 'aria-label': 'Alejar', title: 'Alejar' }), button('+', () => zoom(1.35), { 'aria-label': 'Acercar', title: 'Acercar' }), button('Volver al encuadre', () => halt(false)))
  function step() {
    const foot = kept.view === 'walk', [away, near] = [lens.children[1], lens.children[2]]
    next.hidden = !foot
    for (const [b, text] of [[away, foot ? 'Retroceder' : 'Alejar'], [near, foot ? 'Avanzar' : 'Acercar']] as const) {
      b.setAttribute('aria-label', text); b.setAttribute('title', text)
    }
    view.setAttribute('aria-label', `Escena de ${NAMES[kept.scale]}. ${foot ? 'Flechas arriba y abajo para caminar, izquierda y derecha para girar, N para la siguiente parada, cero para volver.' : 'Flechas para desplazarte, más y menos para acercarte, cero para volver al encuadre.'}`)
  }
  view.addEventListener('keydown', e => {
    const foot = kept.view === 'walk', far = 60, keys: Record<string, () => void> = {
      ArrowLeft: () => move(foot ? 90 : far, 0), ArrowRight: () => move(foot ? -90 : -far, 0), ArrowUp: () => foot ? zoom(1.2) : move(0, far), ArrowDown: () => foot ? zoom(1 / 1.2) : move(0, -far),
      '+': () => zoom(1.25), '=': () => zoom(1.25), '-': () => zoom(1 / 1.25), 0: () => halt(false), n: () => { if (foot) halt(true) } }
    const act = keys[e.key.length === 1 ? e.key.toLowerCase() : e.key]
    if (!act || e.ctrlKey || e.altKey || e.metaKey) return
    e.preventDefault()
    act()
  })
  /** The names of the collections and of the buildings, near what the room says that they are of (labels.ts). They are measured once, and nothing is worked out while the picture is still. */
  const labels = new Map<string, { b: HTMLButtonElement; w: number; h: number }>(), leads = s('svg', { class: 'leads', 'aria-hidden': 'true' }), rest = h('p', { class: 'rest', hidden: '' })
  names.append(leads)
  let were = new Map<string, Put>(), framed = true, later = 0          // framed: the picture is one of the prepared ones, and each name goes to its best place; when it is carried by hand, names stay where they were
  const press = (kind: Kind, i: number) => kind === 'door' ? go(SCALES[i]) : collect(i), called = (kind: Kind, i: number) => kind === 'door' ? NAMES[SCALES[i]] : groups[i].name
  function label(kind: Kind, i: number) {
    const b = button(called(kind, i), () => press(kind, i), { class: kind, 'data-slot': kind === 'door' || i > 2 ? 'other' : String(i) })
    const on = () => { room?.point(kind, i); hover(kind, i) }, off = () => { if (b.matches(':hover, :focus-visible')) return; room?.point('book', -1); say() }
    for (const e of ['pointerenter', 'focus']) b.addEventListener(e, on)
    for (const e of ['pointerleave', 'blur']) b.addEventListener(e, off)
    names.append(b)
    return { b, w: b.offsetWidth, h: b.offsetHeight }
  }
  function away(b: HTMLButtonElement) { if (b === document.activeElement) view.focus({ preventScroll: true }); b.hidden = true }       // it was pressed with the keyboard, and goes away with the place
  function name() {
    const frame = names.getBoundingClientRect(), inside = (r: DOMRect) => ({ x0: r.left - frame.left, x1: r.right - frame.left, y0: r.top - frame.top, y1: r.bottom - frame.top }), left = new Set(labels.keys())
    const seen = marks.at.filter(m => m.x > 0.03 && m.x < 0.97 && m.y > 0.03 && m.y < 0.97 && (m.kind === 'door' || groups[m.index].records)).map(m => {
      const key = m.kind + m.index
      left.delete(key)
      if (!labels.has(key)) labels.set(key, label(m.kind, m.index))
      const { b, w, h } = labels.get(key)!, mine = m.kind === 'group' && filter === m.index, focus = b === document.activeElement
      if (m.kind === 'group') b.setAttribute('aria-pressed', String(mine))
      return { key, x: m.x * frame.width, y: m.y * frame.height + (m.hangs ? h : 0), point: m.y * frame.height, w, h, rank: focus ? 0 : mine ? 1 : 2, must: focus || mine }
    })
    for (const key of left) away(labels.get(key)!.b)             // out of the picture, but in its place for when it comes back: the order of the keyboard does not change
    // A name of a collection can be over the wall of a building, which is much bigger than it, but not over its door; and never over another collection.
    const lines = marks.shapes.map(o => ({ key: (o.kind ?? '') + o.index, line: o.line.map(([x, y]): [number, number] => [x * frame.width, y * frame.height]) })), controls = [lens, map.element, tip].map(e => inside(e.getBoundingClientRect()))
    const [doors, others] = [seen.filter(n => n.key.startsWith('door')), seen.filter(n => !n.key.startsWith('door'))], size = { w: frame.width, h: frame.height }, before = framed ? new Map() : were
    were = new Map()
    let way = ''
    for (const [mine, outlines] of [[others, lines.filter(o => !o.key.startsWith('door'))], [doors, lines]] as const) for (const [key, put] of settle(mine, outlines, controls, size, before)) {
      const { b, w, h } = labels.get(key)!, n = mine.find(n => n.key === key)!
      b.hidden = !put
      if (!put) continue
      were.set(key, put)
      controls.push({ x0: put.x - w / 2, x1: put.x + w / 2, y0: put.y - h, y1: put.y })
      b.style.setProperty('left', `${Math.round(put.x)}px`)
      b.style.setProperty('top', `${Math.round(put.y)}px`)
      if (put.lead) way += `M${Math.max(put.x - w / 2 + 8, Math.min(put.x + w / 2 - 8, n.x)).toFixed(1)} ${(put.y < put.lead[1] ? put.y : put.y - h).toFixed(1)}L${put.lead[0].toFixed(1)} ${put.lead[1].toFixed(1)}`
    }
    leads.replaceChildren(...way ? [s('path', { d: way }), s('path', { d: way })] : [])
    window.clearTimeout(later)
    later = window.setTimeout(offer, 500)
  }
  /** What can be chosen in this place and has no name on the picture now, because it is behind or does not fit: it is offered beside the list. Without the room, the collections. */
  function offer() {
    const all: [Kind, number][] = [...groups.filter(g => g.records).map((g): [Kind, number] => ['group', g.slot]), ...(kept.scale === 'campus' && room ? [0, 1, 2].map((i): [Kind, number] => ['door', i]) : [])]
    const out = room && stage.dataset.state !== 'ready' ? [] : all.filter(([kind, i]) => !room || !were.has(kind + i)), now = out.map(o => o.join('')).join() + !room
    if (rest.dataset.now === now) return
    if (rest.contains(document.activeElement)) view.isConnected ? view.focus({ preventScroll: true }) : list.shelf.element.focus({ preventScroll: true })
    rest.dataset.now = now
    rest.hidden = !out.length
    rest.replaceChildren(room ? 'Sin rótulo en esta vista: ' : 'Por colección: ', ...out.flatMap(([kind, i], k) => [k ? ', ' : '', button(called(kind, i), () => press(kind, i), { class: 'link' })]))
  }
  function hover(kind: Kind, i: number) {
    if (i < 0) { say(); return }
    tip.textContent = kind === 'book' ? `${all[i].untrusted.name}, ${version(all[i].declared_ref)}` : kind === 'group' ? `${groups[i].name}, ${plural(groups[i].records, 'registro', 'registros')}` : `Entrar en ${NAMES[SCALES[i]]}`
  }
  function go(to: Scale) {
    kept.scale = to
    framed = true
    scales.set(to)
    map.set(to)
    step()
    if (filter >= 0) fill(-1)
    about()
    if (!room) return
    stage.dataset.state = 'opening'
    tip.textContent = 'Abriendo…'
    marks = { at: [], shapes: [] }
    for (const { b } of labels.values()) { away(b); b.remove() }
    labels.clear(); name()
    room.choose({ scale: to })
  }

  function start() {
    room?.end()
    const canvas = h('canvas', { 'aria-hidden': 'true' })
    tip.textContent = 'Abriendo…'
    view.replaceChildren(canvas)
    stage.dataset.state = 'opening'
    stage.replaceChildren(view, names, tip, lens, map.element)
    for (const f of [...controls.querySelectorAll('fieldset'), low, pause]) f.disabled = false
    if (shell.calm) { pause.disabled = true; pause.title = 'Con menos movimiento, la escena queda quieta.' }
    try {
      room = new Room(canvas, all, { ...kept, hour: hour(), low: shell.low, still: shell.calm, theme: shell.theme() }, {
        ready(scale, shown) {
          if (scale !== kept.scale) return                       // the person has already asked for another one
          stage.dataset.state = 'ready'
          say()
          name()
          const there = groups.filter(g => g.records).length
          count.textContent = scale !== 'house' ? `${plural(census.records, 'registro', 'registros')} en ${plural(there, 'grupo', 'grupos')} por colección.` : shown < census.records ? `En la estantería caben ${shown} de ${census.records}.` : `${plural(shown, 'libro', 'libros')} en la estantería.`
          if (now >= 0) room?.select(now); else if (filter >= 0) room?.group(filter)
        },
        picked: (kind, i) => kind === 'book' ? choose(i, true) : kind === 'group' ? collect(i) : go(SCALES[i]),
        hover(kind, i) { canvas.classList.toggle('over', i >= 0); hover(kind, i) },
        marks(at) { marks = at; name() },
        failed: without })
    } catch { without('INTERNAL') }
  }
  function without(why: Failure) {
    room = null
    stage.dataset.state = 'failed'
    for (const f of [...controls.querySelectorAll('fieldset'), low, pause]) f.disabled = true
    count.textContent = plural(all.length, 'libro en la lista.', 'libros en la lista.')
    offer()
    stage.replaceChildren(h('div', { class: 'notice', role: 'alert' }, h('h2', {}, WHY[why]), h('p', {}, 'La lista de libros y las fichas funcionan igual sin la sala.'),
      h('p', { class: 'quiet' }, `Código: ${why}`), button('Reintentar', start, { class: 'main' })))
  }

  fill(-1); about(); step(); map.set(kept.scale)
  const at = route.at ? all.findIndex(b => b.id === route.at) : -1
  const node = page('campus', h('div', { class: 'bar' }, title('Campus'), count, h('span', { class: 'gap' }), agents, low, pause, button('Ver como lista', () => shell.go({ view: 'explore' }))), controls,
    h('div', { class: 'split' }, stage, h('aside', { 'aria-label': 'Libros' }, guests.element, detail, rest, heading, rows)))
  return { title: 'Campus', node, focus: at >= 0 ? list.shelf.element : undefined, leave: () => { guests.stop(); window.clearTimeout(later); room?.end(); room = null }, themed: () => { tell(); room?.choose({ theme: shell.theme(), hour: hour() }) },
    shown() { start(); if (kept.agents) guests.start(); if (at >= 0) { list.shelf.select(at); choose(at, false) } } }
}
