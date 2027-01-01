// The parts of a whole around a dial: one arc for each part, whatever it is worth, so that it costs the same with thirty records and with a million.
// The arcs are the drawing; the list beside them has the same names and numbers in words, and is what somebody who does not see it reads. Owner: dashboard.
import { h, s } from '../dom.js'

/** `loose`: records that are in no collection. They are not one more collection, and are drawn as a line without a filling. */
export interface Slice { label: string; value: number; slot: number | null; loose?: boolean }
const figure = (n: number) => n.toLocaleString('es-MX')
const C = 130, GAP = 3                                           // the middle of the drawing and the space between two arcs, in units of the drawing

const at = (r: number, turn: number) => `${(C + r * Math.sin(turn * 2 * Math.PI)).toFixed(2)} ${(C - r * Math.cos(turn * 2 * Math.PI)).toFixed(2)}`
/** A piece of the ring, from one part of the turn to another (0 is above, and it goes as a clock does). */
function arc(from: number, to: number, inner: number, outer: number, gap: number): string {
  if (to - from > 0.9999) return `M${at(outer, 0)}A${outer} ${outer} 0 1 1 ${at(outer, 0.5)}A${outer} ${outer} 0 1 1 ${at(outer, 0)}ZM${at(inner, 0)}A${inner} ${inner} 0 1 0 ${at(inner, 0.5)}A${inner} ${inner} 0 1 0 ${at(inner, 0)}Z`
  const trim = (r: number) => Math.min((to - from) * 0.45, gap / 2 / r / 2 / Math.PI), o = trim(outer), i = trim(inner), big = to - from > 0.5 ? 1 : 0
  return `M${at(outer, from + o)}A${outer} ${outer} 0 ${big} 1 ${at(outer, to - o)}L${at(inner, to - i)}A${inner} ${inner} 0 ${big} 0 ${at(inner, from + i)}Z`
}
const which = (p: Slice): Record<string, string> => p.loose ? { 'data-slot': 'other', 'data-loose': '' } : { 'data-slot': String(p.slot ?? 'other') }
const share = (n: number, total: number) => { const p = 100 * n / total; return p > 0 && p < 0.1 ? 'menos de 0.1 %' : p.toLocaleString('es-MX', { maximumFractionDigits: 1 }) + ' %' }

/** `total` can be more than the sum: the rest stays as the empty dial. */
export function dial(slices: Slice[], total: number, unit: [string, string]): HTMLElement {
  const seen = slices.filter(p => p.value > 0), big = s('text', { class: 'big', x: String(C), y: String(C + 11), 'text-anchor': 'middle' }), under = s('text', { class: 'under', x: String(C), y: String(C + 34), 'text-anchor': 'middle' })
  const names = seen.map(p => h('li', {}, h('span', { class: 'swatch', 'aria-hidden': 'true', ...which(p) }), h('span', { class: 'what' }, p.label), h('b', {}, figure(p.value)), h('span', { class: 'percent' }, share(p.value, total))))
  let from = 0
  const arcs = seen.map(p => { const start = from; from += p.value / total; return s('path', { class: 'arc', ...which(p), d: arc(start, from, 84, 108, seen.length > 1 || from < 0.9999 ? GAP : 0) }) })
  const show = (i: number) => {                                  // the middle says the whole, or the part that the pointer is on
    const p = seen[i], n = p ? p.value : total
    big.textContent = figure(n); big.style.setProperty('--size', `${Math.min(58, Math.floor(230 / figure(n).length))}px`); under.textContent = p ? share(p.value, total) : n === 1 ? unit[0] : unit[1]
    for (const list of [arcs, names]) list.forEach((e, k) => e.toggleAttribute('data-off', !!p && k !== i))
  }
  for (const list of [arcs, names]) list.forEach((e, i) => { e.addEventListener('pointerenter', () => show(i)); e.addEventListener('pointerleave', () => show(-1)) })
  show(-1)
  // A ring of the armillary sphere of the Gran biblioteca: thin, open, and leaning as the axis of the Earth does. It counts nothing, and is the same whatever the numbers are.
  const sphere = s('g', { class: 'sphere', transform: `rotate(-23.5 ${C} ${C})` }, s('path', { d: 'M22.61 186.0A124 112 0 1 1 83.55 233.84' }), s('circle', { cx: '254', cy: '130', r: '3.5' }))
  return h('div', { class: 'dial' }, s('svg', { viewBox: '0 0 260 260', 'aria-hidden': 'true' }, sphere, s('circle', { class: 'track', cx: String(C), cy: String(C), r: '96' }), ...arcs, big, under),
    h('ul', {}, ...names))
}
