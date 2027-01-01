// Drawings of real numbers. Every one has its unit, its total, words for each part, a version in plain characters made with the same numbers
// and a table for whoever does not see it. Nothing here is decoration. Owner: dashboard; other pages use ring and bars.
import { button, h, s, type Child } from './dom.js'
import { table } from './ui.js'

/** `slot` is the colour of a collection (0..2, null for the others); `tone` is the colour of a state. One of them, never both. */
export interface Part { label: string; value: number; slot?: number | null; tone?: 'plain' | 'good' | 'warn' | 'bad'; note?: string }
export interface Chart { title: string; unit: [string, string]; total?: number; note?: string }
/** A number for each pair: values[row][column]; null when nobody could read it, which is not zero. The colour is the one of the row. `lack`: the column of those that say nothing. */
export interface Pairs { rows: { label: string; slot?: number | null }[]; columns: { label: string; lack?: boolean }[]; values: (number | null)[][]; names: [string, string]; all: [string, string] }

const colour = (p: { tone?: string; slot?: number | null }): Record<string, string> => p.tone ? { 'data-tone': p.tone } : { 'data-slot': String(p.slot ?? 'other') }
const figure = (n: number) => n.toLocaleString('es-MX')
const amount = (n: number, [one, many]: [string, string]) => `${figure(n)} ${n === 1 ? one : many}`
const share = (n: number, total: number) => total ? (100 * n / total).toLocaleString('es-MX', { maximumFractionDigits: 1 }) + ' %' : ''
const sum = (parts: { value: number }[]) => parts.reduce((n, p) => n + p.value, 0)
const cut = (text: string, most: number) => { const c = [...text]; return c.length > most ? c.slice(0, most - 1).join('') + '…' : text }
const fit = (text: string, size: number) => { const t = cut(text, size); return t + ' '.repeat(size - [...t].length) }
const letter = (i: number) => String.fromCharCode(97 + i % 26)          // the same key in the drawing, in the legend and in the version in characters

interface Mark { element: SVGElement | HTMLElement; text: string }
let made = 0
/** The drawing is one stop of the keyboard: the arrows go from mark to mark, as the pointer does, and the line below says what each one is worth. `across`: how many marks a row has. */
function readable(svg: SVGElement | HTMLElement, marks: Mark[], name: string, first: string, across = 1): HTMLElement[] {
  const line = h('p', { class: 'readout' }, first), group = `chart-${++made}`
  const plot = h('div', { class: 'plot', role: 'listbox', tabindex: '0', 'aria-label': `${name}. Con las flechas se lee cada parte.` }, svg)
  let now = -1
  const show = (i: number) => {
    if (i === now) return
    marks[now]?.element.setAttribute('aria-selected', 'false')
    now = i
    marks[now]?.element.setAttribute('aria-selected', 'true')
    i < 0 ? plot.removeAttribute('aria-activedescendant') : plot.setAttribute('aria-activedescendant', marks[i].element.id)
    plot.toggleAttribute('data-reading', i >= 0)
    line.textContent = i < 0 ? first : marks[i].text
  }
  marks.forEach(({ element, text }, i) => {
    element.id = `${group}-${i}`
    for (const [k, v] of [['role', 'option'], ['aria-selected', 'false'], ['aria-label', text]]) element.setAttribute(k, v)
    element.addEventListener('pointerenter', () => show(i))
  })
  plot.addEventListener('pointerleave', () => show(-1))
  plot.addEventListener('blur', () => show(-1))
  plot.addEventListener('keydown', e => {
    const to = { ArrowRight: now + 1, ArrowDown: now < 0 ? 0 : now + across, ArrowLeft: now - 1, ArrowUp: now - across, Home: 0, End: marks.length - 1 }[e.key]
    if (to === undefined || !marks.length) return
    e.preventDefault()
    if (across > 1 && now >= 0 && (to < 0 || to >= marks.length)) return                         // there is no row above or below
    show(Math.max(0, Math.min(marks.length - 1, to)))
  })
  return [plot, line]
}

function frame(kind: string, c: Chart, drawing: Child[], legend: Child, text: string[], twin: HTMLElement): HTMLElement {
  const plain = h('pre', { class: 'plain-text', 'aria-hidden': 'true', hidden: '' }, text.join('\n'))
  const whole = h('figure', { class: 'chart ' + kind, 'aria-label': c.title }, h('figcaption', {}, c.title), h('div', { class: 'seen' }, ...drawing, legend), plain,
    h('div', { class: 'ways' }, button('Ver en texto', function () {
      const on = whole.toggleAttribute('data-plain')
      plain.hidden = !on
      whole.querySelector('.ways button')!.textContent = on ? 'Ver el dibujo' : 'Ver en texto'
    }, { class: 'link' }), h('details', {}, h('summary', {}, 'Ver como tabla'), twin)), c.note && h('p', { class: 'quiet' }, c.note))
  return whole
}
const listed = (parts: Part[], keys: boolean) => h('ul', { class: 'legend' }, ...parts.map((p, i) => h('li', {}, h('span', { class: 'swatch', 'aria-hidden': 'true', ...colour(p) }), keys && h('span', { class: 'key', 'aria-hidden': 'true' }, letter(i)),
  h('span', { class: 'what' }, p.label), h('b', {}, figure(p.value)), p.note && h('span', { class: 'quiet' }, p.note))))
const parted = (parts: Part[], c: Chart, total: number) => table(c.title, ['Parte', 'Cantidad', 'De un total de ' + amount(total, c.unit)], parts.map(p => [p.label, figure(p.value), share(p.value, total)]))

// ---------------------------------------------------------------------------------------------------------------- parts of a whole
const DOOR = 26, BETWEEN = 3.2, PIECES = 90                     // degrees left open at the bottom and between two parts; up to how many units each one is a piece

/** Where each part is, in degrees from the top, clockwise. It starts beside the door, so the first colour and the last one never touch. */
function round(parts: Part[], total: number) {
  const seen = parts.map((p, i) => ({ p, i })).filter(x => x.p.value > 0), rest = Math.max(0, total - sum(parts)), gaps = seen.length - 1 + (rest ? 1 : 0)
  const unit = total ? (360 - DOOR - BETWEEN * Math.max(0, gaps)) / total : 0
  let at = 180 + DOOR / 2
  const arcs = seen.map(({ p, i }) => { const from = at; at += p.value * unit + BETWEEN; return { p, i, from, to: from + p.value * unit } })
  return { unit, arcs, rest: rest ? [at, at + rest * unit] as const : null }
}
function sector(from: number, to: number, inner: number, outer: number, gap: number): string {
  const point = (r: number, deg: number) => { const a = deg * Math.PI / 180; return `${(120 + r * Math.sin(a)).toFixed(2)} ${(120 - r * Math.cos(a)).toFixed(2)}` }
  const trim = (r: number) => Math.min((to - from) / 2 - 0.05, gap / 2 / r * 180 / Math.PI), o = trim(outer), i = trim(inner), big = to - from > 180 ? 1 : 0
  return `M${point(outer, from + o)}A${outer} ${outer} 0 ${big} 1 ${point(outer, to - o)}L${point(inner, to - i)}A${inner} ${inner} 0 ${big} 0 ${point(inner, from + i)}Z`
}

/** Parts of a whole, as the plan of a round reading room: each unit is a piece of the wall, and the total is in the middle. */
export function ring(parts: Part[], c: Chart): HTMLElement {
  const total = Math.max(c.total ?? 0, sum(parts)), { unit, arcs, rest } = round(parts, total), pieces = total <= PIECES && parts.every(p => Number.isInteger(p.value))
  const wall = (from: number, to: number, n: number) => pieces ? Array.from({ length: n }, (_, k) => sector(from + k * unit, from + (k + 1) * unit, 74, 108, 2)).join('') : sector(from, to, 74, 108, 0)
  const marks = arcs.map(({ p, i, from, to }) => {
    const middle = (from + to) / 2 * Math.PI / 180
    return { text: `${p.label}: ${amount(p.value, c.unit)}, ${share(p.value, total)} de ${figure(total)}`, element: s('g', { class: 'arc', ...colour(p) }, s('path', { class: 'hit', d: sector(from, to, 60, 118, 0) }), s('path', { class: 'wall', d: wall(from, to, p.value) }),
      parts.length > 1 && s('text', { class: 'key', x: (120 + 64 * Math.sin(middle)).toFixed(1), y: (120 - 64 * Math.cos(middle) + 3.5).toFixed(1), 'text-anchor': 'middle' }, letter(i))) }
  })
  const svg = s('svg', { viewBox: '0 0 240 240', role: 'presentation' }, !total && s('path', { class: 'track', d: sector(180 + DOOR / 2, 540 - DOOR / 2, 74, 108, 0) }),
    rest && s('path', { class: 'track', d: wall(rest[0], rest[1], Math.round((rest[1] - rest[0]) / unit)) }), ...marks.map(m => m.element),
    s('text', { class: 'big', x: '120', y: '126', 'text-anchor': 'middle' }, figure(total)), s('text', { class: 'unit', x: '120', y: '143', 'text-anchor': 'middle' }, total === 1 ? c.unit[0] : c.unit[1]))
  return frame('ring', c, readable(svg, marks, c.title, pieces && total ? `Cada pieza es 1 ${c.unit[0]}.` : 'El largo de cada arco es su parte del total.'), listed(parts, parts.length > 1),
    plainRing(parts, c, total), parted(parts, c, total))
}
function plainRing(parts: Part[], c: Chart, total: number): string[] {
  const { arcs, rest } = round(parts, total), wide = 37, tall = 17, middle = [figure(total), cut(total === 1 ? c.unit[0] : c.unit[1], 16)]
  const at = (x: number, y: number) => {
    const dx = (x - (wide - 1) / 2) / 2, dy = y - (tall - 1) / 2, r = Math.hypot(dx, dy), deg = ((Math.atan2(dx, -dy) * 180 / Math.PI + 360 - 180 - DOOR / 2) % 360 + 360) % 360 + 180 + DOOR / 2
    if (r > 8.7 || r < 5.4) return ' '
    const arc = arcs.find(a => deg >= a.from - 0.01 && deg <= a.to + 0.01)
    return arc ? letter(arc.i) : (rest && deg >= rest[0] && deg <= rest[1]) || !total ? '.' : ' '
  }
  const label = Math.min(24, Math.max(...parts.map(p => [...p.label].length), 1)), widest = (words: string[]) => Math.max(1, ...words.map(w => w.length)), size = widest(parts.map(p => figure(p.value))), of = widest(parts.map(p => share(p.value, total)))
  const keys = parts.map((p, i) => `${letter(i)}  ${fit(p.label, label)}  ${figure(p.value).padStart(size)}  ${share(p.value, total).padStart(of)}`), top = Math.max(0, Math.floor((tall - keys.length) / 2))
  return Array.from({ length: Math.max(tall, keys.length) }, (_, y) => {
    let row = y < tall ? Array.from({ length: wide }, (_, x) => at(x, y)).join('') : ' '.repeat(wide)
    const word = middle[y - (tall - 1) / 2]
    if (word) { const from = Math.floor((wide - word.length) / 2); row = row.slice(0, from) + word + row.slice(from + word.length) }
    return `${row}   ${keys[y - top] ?? ''}`.trimEnd()
  })
}

/** Amounts side by side, all from the same zero, each with its name and its number. */
export function bars(parts: Part[], c: Chart): HTMLElement {
  const total = c.total ?? sum(parts), most = Math.max(1, ...parts.map(p => p.value)), wide = Math.min(24, Math.max(...parts.map(p => [...p.label].length), 1))
  return frame('bars', c, [], h('ul', { class: 'legend' }, ...parts.map(p => {
    const bar = h('span', { class: 'fill', 'aria-hidden': 'true', title: `${p.label}: ${amount(p.value, c.unit)}`, ...colour(p) })
    bar.style.setProperty('--part', String(p.value / most))
    return h('li', {}, h('span', { class: 'what' }, p.label), h('span', { class: 'row' }, bar), h('b', {}, figure(p.value)), p.note && h('span', { class: 'quiet' }, p.note))
  })), [...parts.map(p => `${fit(p.label, wide)}  ${'#'.repeat(Math.round(32 * p.value / most)).padEnd(32, '.')}  ${figure(p.value)}`), '', `# hasta ${amount(most, c.unit)}`], parted(parts, c, total))
}

// ------------------------------------------------------------------------------------- a number for each pair, as a window of panes
const TONES = 4
/** One pane of glass for each pair, with its number, and the sums of each row, of each column and of all. The colour is the row and its tone, in four steps, how much there is; a zero has no glass. */
export function panes(g: Pairs, c: Chart): HTMLElement {
  const { rows, columns, values } = g, sure = (v: (number | null)[]) => v.reduce((n: number, x) => n + (x ?? 0), 0), most = Math.max(1, ...values.flat().map(v => v ?? 0))
  const down = columns.map((_, k) => sure(values.map(r => r[k]))), whole = sure(down), said = (v: number | null) => v === null ? 'no se pudo leer' : amount(v, c.unit), marks: Mark[] = []
  const cell = (v: number | null, text: string, kind: string, more: Record<string, string> = {}) => {
    const element = h('div', { class: 'pane ' + (v === null ? 'unknown' : v || kind === 'sum' ? kind : 'none ' + kind).trim(), ...more }, v === null ? '?' : figure(v))
    marks.push({ element, text })
    return element
  }
  const line = (first: Child, ...cells: Child[]) => h('div', { class: 'line-of-panes', role: 'presentation' }, first, ...cells), top = (text: string, more = '') => h('span', { class: 'top ' + more, title: text }, h('span', {}, text))
  const window_ = h('div', { class: 'window', role: 'presentation' }, h('div', { class: 'line-of-panes', 'aria-hidden': 'true' }, h('span', {}), ...columns.map(k => top(k.label, k.lack ? 'lack' : '')), top('Total', 'sum')),
    ...rows.map((row, r) => line(h('span', { class: 'of-row', 'aria-hidden': 'true', ...colour(row) }, row.label), ...columns.map((k, i) => { const v = values[r][i]; return cell(v, `${row.label}, ${k.label}: ${said(v)}`, k.lack ? 'lack' : '', { ...colour(row), 'data-tone-of': String(v ? Math.ceil(TONES * v / most) : 0) }) }),
      cell(sure(values[r]), `${row.label}, ${g.all[1]}: ${amount(sure(values[r]), c.unit)}`, 'sum'))),
    line(h('span', { class: 'of-row sum', 'aria-hidden': 'true' }, 'Total'), ...columns.map((k, i) => cell(down[i], `${g.all[0]}, ${k.label}: ${amount(down[i], c.unit)}`, 'sum')), cell(whole, `${g.all[0]}, ${g.all[1]}: ${amount(whole, c.unit)}`, 'sum all')))
  window_.style.setProperty('--columns', String(columns.length))
  return frame('panes', c, readable(window_, marks, c.title, 'Cada número es exacto. Pasa por un panel, o usa las flechas, para leerlo con su nombre completo.', columns.length + 1), null, plainPanes(g, down, whole),
    table(c.title, [`${g.names[0]} y ${g.names[1].toLowerCase()}`, ...columns.map(k => k.label), 'Total'], [...rows.map((row, r) => [row.label, ...values[r].map(v => v === null ? 'no se pudo leer' : figure(v)), figure(sure(values[r]))]), ['Total', ...down.map(figure), figure(whole)]]))
}
/** The same in plain characters: each column has a letter, and its whole name is below. */
function plainPanes({ rows, columns, values }: Pairs, down: number[], whole: number): string[] {
  const cells = [...values.map(r => [...r.map(v => v === null ? '?' : figure(v)), figure(r.reduce((n: number, v) => n + (v ?? 0), 0))]), [...down.map(figure), figure(whole)]], wide = Math.max(5, ...cells.flat().map(t => t.length)) + 2
  const names = Math.min(24, Math.max(5, ...rows.map(r => [...r.label].length))), row = (first: string, list: string[]) => fit(first, names) + list.map(t => t.padStart(wide)).join('')
  return [row('', [...columns.map((_, i) => letter(i)), 'Total']), ...rows.map((r, i) => row(r.label, cells[i])), row('Total', cells.at(-1)!), '', ...columns.map((k, i) => `${letter(i)}  ${k.label}`)]
}
