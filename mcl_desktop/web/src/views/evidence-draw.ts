// The measurements of one evaluation: each case as a thread between its two values, and beside it the differences with their interval.
// Every number is one of mcl_evaluation or one that was measured; nothing is smoothed or guessed. Owner: evidence.
import { h, s, type Child } from '../dom.js'
import { table } from '../ui.js'

export interface Measured {
  pairs: [number | string | null, number | string | null][]; higher: boolean; margin: number; confidence: number; estimate: number | null; low: number | null; high: number | null
  units_better: number | null; units_worse: number | null; units_equal: number | null; worst_case: { estimate: number; low: number; high: number } | null; untrusted: { units: string[] }
}
const shown = (n: number) => n.toLocaleString('es-MX', { maximumFractionDigits: 1 })
export const percent = (v: number) => shown(100 * v) + ' %'
/** A difference between two percentages is in points, and always says its sign. */
export const points = (v: number) => (Math.abs(v) < 5e-4 ? '' : v > 0 ? '+' : '−') + shown(Math.abs(100 * v))
const TOP = 40, FLOOR = 286, NOTHING = 316, LEFT = 104, RIGHT = 440
const at = (n: number) => n.toFixed(1), y = (v: number) => FLOOR - v * (FLOOR - TOP)

interface Case { name: string; before: number | string | null; after: number | string | null; gain: number | null; kind: 'for' | 'against' | 'same' | 'missing' }
const text = (x: number, place: number, words: string, anchor = 'middle', kind = '') => s('text', { x: at(x), y: at(place), 'text-anchor': anchor, class: kind }, words)
const line = (kind: string, x1: number, y1: number, x2: number, y2: number) => s('line', { class: kind, x1: at(x1), y1: at(y1), x2: at(x2), y2: at(y2) })
const dot = (kind: string, cx: number, cy: number, r: number) => s('circle', { class: kind, cx: at(cx), cy: at(cy), r: String(r) })

/** One thread for each case. A value that is missing is a hollow mark under the scale, never a zero. */
function threads(cases: Case[], names: [string, string], tall: number): [SVGElement, SVGElement[]] {
  const drawn = cases.map(c => {
    const ends = ([[LEFT, c.before], [RIGHT, c.after]] as const).map(([x, v]) => ({ x, y: typeof v === 'number' ? y(v) : NOTHING, real: typeof v === 'number' }))
    return s('g', { class: 'thread', 'data-outcome': c.kind }, line('string', ends[0].x, ends[0].y, ends[1].x, ends[1].y), ...ends.map(e => dot(e.real ? 'end' : 'end hollow', e.x, e.y, 4)))
  })
  return [s('svg', { viewBox: `0 0 540 ${tall}`, role: 'presentation' }, ...[0, 0.5, 1].flatMap(v => [line('grid', 56, y(v), RIGHT + 24, y(v)), text(48, y(v) + 4, percent(v), 'end', 'scale')]),
    cases.some(c => c.kind === 'missing') && text(48, NOTHING + 4, 'Sin dato', 'end', 'scale'), text(LEFT, 18, names[0]), text(RIGHT, 18, names[1]), ...drawn), drawn]
}

/** The same cases by their difference, from the same zero; the band is the margin of the plan, and the bar the mean with its interval. */
function differences(cases: Case[], d: Measured, tall: number): [SVGElement, (SVGElement | null)[]] {
  const most = Math.max(d.margin * 1.5, ...cases.map(c => Math.abs(c.gain ?? 0)), ...[d.low, d.high, d.worst_case?.low, d.worst_case?.high].map(v => Math.abs(v ?? 0))), reach = Math.ceil(most * 10 + 0.2) / 10
  const middle = (TOP + FLOOR) / 2, up = (v: number) => middle - v / reach * (FLOOR - TOP) / 2, taken: [number, number][] = []
  const beside = (c: Case) => {                                  // two cases with nearly the same difference go side by side
    const place = up(c.gain!)
    for (let k = 0; ; k++) { const x = 104 + (k % 2 ? 1 : -1) * Math.ceil(k / 2) * 9; if (!taken.some(([a, b]) => Math.hypot(a - x, b - place) < 8.5)) { taken.push([x, place]); return dot('case', x, place, 3.5) } }
  }
  const drawn = cases.map(c => c.gain === null ? null : s('g', { class: 'thread', 'data-outcome': c.kind }, beside(c)))
  const bar = (x: number, kind: string, mean: number, low: number, high: number) => s('g', { class: kind }, line('span', x, up(low), x, up(high)), line('span', x - 5, up(low), x + 5, up(low)), line('span', x - 5, up(high), x + 5, up(high)), dot('mean', x, up(mean), 4.5))
  return [s('svg', { viewBox: `0 0 260 ${tall}`, role: 'presentation' }, s('rect', { class: 'margin', x: '48', y: at(up(d.margin)), width: '200', height: at(up(-d.margin) - up(d.margin)) }),
    ...[reach, -reach].flatMap(v => [line('grid', 48, up(v), 248, up(v)), text(40, up(v) + 4, points(v), 'end', 'scale')]), line('zero', 48, middle, 248, middle), text(40, middle + 4, '0', 'end', 'scale'), text(148, 18, 'Diferencia, en puntos'), ...drawn,
    d.worst_case && bar(172, 'worst', d.worst_case.estimate, d.worst_case.low, d.worst_case.high), d.estimate !== null && bar(200, 'interval', d.estimate, d.low!, d.high!),
    d.estimate !== null && text(212, Math.abs(up(d.estimate) - middle) < 12 ? middle - 9 : up(d.estimate) + 5, points(d.estimate), 'start', 'number')), drawn]
}

let made = 0
/** Both drawings, read together: the pointer takes the nearest thread and the arrows go from case to case. The table has the same numbers. */
export function measurements(d: Measured, names: [string, string], reasons: Record<string, string>): HTMLElement {
  const cases = d.pairs.map(([before, after], i): Case => {
    const whole = typeof before === 'number' && typeof after === 'number', gain = whole ? (d.higher ? 1 : -1) * ((after as number) - (before as number)) : null
    return { name: d.untrusted.units[i], before, after, gain, kind: gain === null ? 'missing' : Math.abs(gain) < 1e-9 ? 'same' : gain > 0 ? 'for' : 'against' }
  }).filter(c => c.before !== null || c.after !== null)
  const tall = cases.some(c => c.kind === 'missing') ? 330 : 298, [one, left] = threads(cases, names, tall), [two, right] = differences(cases, d, tall), id = `threads-${++made}`, untouched = d.pairs.length - cases.length
  const value = (v: number | string | null) => typeof v === 'number' ? percent(v) : v === null ? 'sin medir' : reasons[v] ?? v
  const words = (c: Case) => `${c.name}: ${value(c.before)} y ${value(c.after)}. ${c.gain === null ? 'No hay diferencia que contar.' : `Diferencia: ${points(c.gain)} puntos.`}`
  const first = `Cada línea es un caso. Pasa por encima o usa las flechas para leerlo.`, out = h('p', { class: 'readout' }, first)
  const plot = h('div', { class: 'plot threads', role: 'listbox', tabindex: '0', 'aria-label': 'Los casos medidos. Con las flechas se lee cada uno.' }, one, two)
  let now = -1
  const show = (i: number) => {
    if (i === now) return
    for (const marks of [left, right]) { marks[now]?.removeAttribute('data-on'); marks[i]?.setAttribute('data-on', ''); if (marks[i]) marks[i]!.parentNode!.append(marks[i]!) }
    left[now]?.setAttribute('aria-selected', 'false'); left[i]?.setAttribute('aria-selected', 'true')
    now = i
    plot.toggleAttribute('data-reading', i >= 0)
    i < 0 ? plot.removeAttribute('aria-activedescendant') : plot.setAttribute('aria-activedescendant', `${id}-${i}`)
    out.textContent = i < 0 ? first : words(cases[i])
  }
  left.forEach((g, i) => { g.id = `${id}-${i}`; for (const [k, v] of [['role', 'option'], ['aria-selected', 'false'], ['aria-label', words(cases[i])]]) g.setAttribute(k, v) })
  one.addEventListener('pointermove', e => {
    const box = one.getBoundingClientRect(), x = Math.min(RIGHT, Math.max(LEFT, (e.clientX - box.left) / box.width * 540)), at = (e.clientY - box.top) / box.height * tall, part = (x - LEFT) / (RIGHT - LEFT)
    const place = (v: number | string | null) => typeof v === 'number' ? y(v) : NOTHING, far = cases.map(c => Math.abs(place(c.before) + part * (place(c.after) - place(c.before)) - at)), near = Math.min(...far)
    show(near < 24 ? far.indexOf(near) : -1)
  })
  right.forEach((g, i) => g?.addEventListener('pointerenter', () => show(i)))
  for (const end of ['pointerleave', 'blur']) plot.addEventListener(end, () => show(-1))
  plot.addEventListener('keydown', e => {
    const to = { ArrowRight: now + 1, ArrowDown: now + 1, ArrowLeft: now - 1, ArrowUp: now - 1, Home: 0, End: cases.length - 1 }[e.key]
    if (to === undefined) return
    e.preventDefault()
    show(Math.max(0, Math.min(cases.length - 1, to)))
  })
  const key = (kind: string, name: string, n: number | null): Child => cases.some(c => c.kind === kind) && h('li', {}, h('span', { class: 'said', 'data-outcome': kind }, name), n !== null && h('b', {}, String(n)))
  return h('figure', { class: 'chart pairs', 'aria-label': 'Mediciones de cada caso' }, plot, out, h('ul', { class: 'keys' }, key('for', 'Mejoró', d.units_better), key('against', 'Empeoró', d.units_worse), key('same', 'Quedó igual', d.units_equal), key('missing', 'Le falta un dato', cases.filter(c => c.kind === 'missing').length)),
    h('p', { class: 'quiet' }, `La banda es el margen de ${shown(100 * d.margin)} puntos que se fijó antes.${d.estimate === null ? '' : ` La barra es la media con su intervalo del ${percent(d.confidence)}.`}${d.worst_case ? ' La punteada, lo mismo si los casos que quedaron fuera hubieran salido lo peor posible.' : ''}`),
    h('details', {}, h('summary', {}, 'Ver como tabla'), table('Mediciones de cada caso', ['Caso', names[0], names[1], 'Diferencia, en puntos'], cases.map(c => [c.name, value(c.before), value(c.after), c.gain === null ? 'No se puede contar' : points(c.gain)]))),
    untouched > 0 && h('p', { class: 'quiet' }, `Otros ${untouched} casos del plan no tienen ninguna medición y no se dibujan.`))
}
