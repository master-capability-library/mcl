// Shelves with their books, and the furniture. The spines of a shelf of one collection are decoration: only the shelf of the house has a book for each record.
import { CircleGeometry, CylinderGeometry } from '../../vendor/three.module.js'
import { ball, BOOKS, C, drum, ring } from './bodies.js'
import type { Kit } from './kit.js'
import { arrange, BAY_WIDTH, ROW_HEIGHT } from './layout.js'

// --- shelves and books -------------------------------------------------------------------------------------------------------
interface Shelf { bays?: number; rows?: number; unit?: number; of?: number; own?: boolean; crown?: boolean; hangs?: boolean }

/** `own` puts the books of the library one by one. `of` fills it for one collection: its spines are decoration and stand together for that collection.
    `hangs`: its name hangs from the cornice, because over it there is something to see. */
export function shelf(k: Kit, { bays = 2, rows = 4, unit = BAY_WIDTH, of, own = false, crown = true, hangs = false }: Shelf) {
  const w = bays * unit, high = rows * ROW_HEIGHT + 0.25, from = -w / 2, slot = of === undefined ? undefined : k.groups[of]
  k.box('wood', C.dark, w + 0.1, high, 0.1, 0, 0, 0.05)
  for (let i = 0; i <= bays; i++) k.box('wood', k.vary(C.wood), 0.16, high, 0.96, from + i * unit, 0, 0.5)
  for (let r = 0; r <= rows; r++) k.box('wood', k.vary(C.wood), w, 0.1, 0.9, 0, r * ROW_HEIGHT + 0.12, 0.48)
  k.box('matte', C.dark, w + 0.1, 0.14, 0.82, 0, 0, 0.46)
  if (crown) { k.box('matte', C.ivory, w + 0.34, 0.14, 1.08, 0, high, 0.54); k.box('matte', C.ivory, w + 0.6, 0.12, 1.22, 0, high + 0.14, 0.61) } else k.box('wood', C.wood, w + 0.24, 0.12, 1.02, 0, high, 0.51)
  k.solid(w + 0.3, high, 1, 0, 0, 0.5)
  const plaque = (x: number, wide: number, s: number) => {
    const z = crown ? 1.25 : 1.05; k.box('matte', BOOKS[s], wide, 0.4, 0.08, x, high - 0.16, z); k.box('matte', C.paper, wide * 0.5, 0.1, 0.03, x, high - 0.01, z + 0.05)
  }
  const spot = (bay: number, row: number, x: number) => [from + bay * unit + x, row * ROW_HEIGHT + 0.22] as const
  if (own) {
    const places = arrange(k.books)
    k.as(30, () => {                                             // as many as when the house was approved
      for (const p of places) {
        const { slot: s, band } = k.books[p.index], [x, y] = spot(p.bay, p.row, 0.1 + p.x)
        k.volume(p.width, p.height, s ?? 3, x, y, 0.62, { band, index: p.index })
        k.pick('book', p.index, p.width, p.height, 0.66, x, y, 0.65)
      }
    })
    for (const s of k.groups) if (s < bays) { plaque(from + (s + 0.5) * unit, 1.6, s); k.mark('group', s, from + (s + 0.5) * unit, high + 0.9, 0.6) }
    // decoration in the shelves without books: it stands for nothing, and the interface says so
    const free = (bay: number, row: number) => !places.some(p => p.bay === bay && p.row === row)
    if (free(0, 0)) for (const x of [0.85, 1.75, 2.65]) crate(k, ...spot(0, 0, x))
    if (free(1, 0)) { crate(k, ...spot(1, 0, 0.8)); pile(k, ...spot(1, 0, 2.3), 4) }
    if (free(1, 3)) sprout(k, ...spot(1, 3, 1), 0.55, 0.8)
    if (free(2, 0)) globe(k, { at: spot(2, 0, 0.5), r: 0.34 })             // to the left of the bay: over the middle it would be right on the head of the librarian
    if (free(2, 3)) pile(k, ...spot(2, 3, 2.2), 3)
    if (free(0, 3)) pile(k, ...spot(0, 3, 2.4), 3)
    return
  }
  if (slot === undefined) {                                      // there is no collection for it: boxes and plants
    for (let b = 0; b < bays; b++) for (let r = 0; r < rows; r++) {
      const c = k.chance(); if (c < 0.3) crate(k, ...spot(b, r, unit * 0.35)); else if (c < 0.5) sprout(k, ...spot(b, r, unit * 0.5), 0.5, 0.7);
      else if (c < 0.65) pile(k, ...spot(b, r, unit * 0.6), 3)
    }
    return
  }
  for (let b = 0; b < bays; b++) for (let r = 0; r < rows; r++) {
    for (let x = 0.12 + k.chance() * 0.1; x < unit - 0.42;) {
      const c = k.chance(), wide = 0.24 + k.chance() * 0.15, tall = 0.7 + k.chance() * 0.26
      if (c < 0.05) {
        const n = 2 + Math.floor(k.chance() * 3);
        for (let i = 0; i < n && x + 0.9 < unit; i++) k.volume(0.17, 0.8, slot, spot(b, r, x + 0.84)[0], spot(b, r, 0)[1] + 0.09 + i * 0.175, 0.6, { lean: Math.PI / 2 });
        x += 0.95; continue
      }
      if (c < 0.1) { x += 0.35; continue }
      const lean = c < 0.16 && x > 0.5 ? 0.16 : 0
      k.volume(wide, tall, slot, spot(b, r, x + wide / 2)[0] + (lean ? 0.16 : 0), spot(b, r, 0)[1] + 0.005 + (lean ? wide * 0.08 : 0), 0.62, { band: Math.floor(k.chance() * 3), lean })
      x += wide + (lean ? 0.2 : 0.02)
    }
  }
  // the plate of a bookcase that can be chosen has a frame and a bigger strip of paper: it can be told from the one that only has boxes without looking at its colour
  const wide = Math.min(2.4, w * 0.4), front = crown ? 1.25 : 1.05
  plaque(0, wide, slot)
  k.box('matte', C.ivory, wide + 0.26, 0.64, 0.06, 0, high - 0.28, front - 0.02); k.box('matte', C.paper, wide * 0.66, 0.16, 0.03, 0, high - 0.04, front + 0.06)
  k.pick('group', slot, w + 0.3, high + 0.3, 1.1, 0, 0, 0.55)
  if (hangs) k.mark('group', slot, 0, high + 0.2, 1.25, true); else k.mark('group', slot, 0, high + 0.9, 0.6)
}
/** Two low shelves back to back. */
export function stack(k: Kit, of: Shelf) {
  shelf(k, { rows: 2, crown: false, ...of }); k.at(0, 0, 0, Math.PI, () => shelf(k, { rows: 2, crown: false, ...of }))
}
function crate(k: Kit, x: number, y: number) {
  k.box('matte', k.vary(0x7a929b, 0.15), 0.78, 0.62, 0.6, x, y, 0.55); k.box('matte', C.paper, 0.3, 0.13, 0.03, x, y + 0.3, 0.855);
  k.box('matte', 0x61777f, 0.82, 0.1, 0.64, x, y + 0.56, 0.55)
}
function pile(k: Kit, x: number, y: number, n: number) {
  for (let i = 0; i < n; i++) k.box('matte', [0x9db0b6, 0x73838c, C.paper, 0x8d8798][i % 4], 0.95 - i * 0.07, 0.14, 0.56, x + (i % 2) * 0.05, y + i * 0.14, 0.55)
}
function sprout(k: Kit, x: number, y: number, z: number, s: number) {
  drum(k, 'matte', C.clay, 0.24 * s, 0.17 * s, 0.38 * s, x, y, z, 8); k.box('matte', C.moss, 0.62 * s, 0.4 * s, 0.56 * s, x, y + 0.36 * s, z);
  k.box('matte', C.sage, 0.4 * s, 0.34 * s, 0.38 * s, x + 0.12 * s, y + 0.7 * s, z - 0.05);
  k.box('matte', C.moss, 0.2 * s, 0.3 * s, 0.2 * s, x - 0.16 * s, y + 0.72 * s, z + 0.08)
}

// --- furniture -----------------------------------------------------------------------------------------------------------------
export function lampOn(k: Kit, { power = 26, stand = 0 }: { power?: number; stand?: number }) {
  const y = stand || 0.62
  drum(k, 'matte', C.graphite, 0.18, 0.24, 0.07, 0, 0, 0, 10); k.box('matte', C.brass, 0.07, y + 0.1, 0.07, 0, 0.05, 0)
  k.body('glow', C.amber, new CylinderGeometry(0.18, 0.44, 0.4, 10, 1, true), 0, y + 0.24, 0);
  k.body('glow', 0xfbe3b4, new CircleGeometry(0.18, 10), 0, y + 0.44, 0, [-Math.PI / 2, 0, 0]);
  k.body('glow', 0xfff0d0, new CircleGeometry(0.42, 10), 0, y + 0.06, 0, [Math.PI / 2, 0, 0])
  if (power) k.lamp(0, y + 1.5, 0.6, power)               // over the shade: right on it, it would burn the table
  if (stand) k.solid(0.5, 2, 0.5)
}
export function chair(k: Kit, { color = C.seat }: { color?: number }) {
  k.box('matte', color, 0.7, 0.12, 0.66, 0, 0.64, 0)
  for (const a of [-0.28, 0.28]) for (const b of [-0.25, 0.25]) k.box('wood', C.dark, 0.09, 0.64, 0.09, a, 0, b)
  for (const a of [-0.28, 0.28]) k.box('wood', C.dark, 0.09, 0.8, 0.09, a, 0.74, -0.28)
  k.box('matte', color, 0.7, 0.42, 0.07, 0, 1.06, -0.28)
}
export function table(k: Kit, { w = 3.6, d = 1.7, lamps = 1, chairs = 2, power = 26 }: { w?: number; d?: number; lamps?: number; chairs?: number; power?: number }) {
  k.box('wood', C.wood, w, 0.14, d, 0, 1.12, 0); k.box('wood', C.dark, w - 0.3, 0.16, d - 0.3, 0, 0.97, 0)
  for (const x of w > 5 ? [-w / 2 + 0.2, 0, w / 2 - 0.2] : [-w / 2 + 0.2, w / 2 - 0.2]) for (const z of [-d / 2 + 0.2, d / 2 - 0.2]) k.box('wood', C.dark, 0.17, 1.12, 0.17, x, 0, z)
  for (let i = 0; i < lamps; i++) k.at(lamps === 1 ? -w * 0.28 : -w / 2 + (i + 0.5) * w / lamps, 1.26, -0.1, 0, () => lampOn(k, { power }))
  for (let i = 0; i < chairs; i++) for (const e of [-1, 1]) {
    const x = -w / 2 + (i + 0.5) * w / chairs + (k.chance() - 0.5) * 0.25
    k.at(x, 0, e * (d / 2 + 0.38 + k.chance() * 0.2), (e > 0 ? Math.PI : 0) + (k.chance() - 0.5) * 0.35, () => chair(k, { color: k.chance() > 0.5 ? C.seat : 0x7d9a86 }))
    if (k.chance() < 0.62) paper(k, x, e * d * 0.24)
  }
  k.solid(w, 1.3, d + 1.1)
}
/** An open book, or a sheet with a pencil. */
function paper(k: Kit, x: number, z: number) {
  if (k.chance() < 0.65) { k.box('matte', C.paper, 0.4, 0.05, 0.52, x - 0.2, 1.265, z, [0, 0, 0.1]); k.box('matte', C.paper, 0.4, 0.05, 0.52, x + 0.2, 1.265, z, [0, 0, -0.1]) } else {
    k.box('matte', C.paper, 0.46, 0.02, 0.6, x, 1.265, z, [0, 0.2, 0]); k.box('matte', C.brass, 0.05, 0.05, 0.42, x + 0.4, 1.265, z, [0, 0.5, 0])
  }
}
export function armchair(k: Kit, { color = C.plum }: { color?: number }) {
  k.box('matte', color, 1.5, 0.5, 1.4, 0, 0.16, 0); k.box('matte', color, 1.5, 1.2, 0.36, 0, 0.6, -0.56, [-0.12, 0, 0]); k.box('matte', C.paper, 1.0, 0.2, 1.0, 0, 0.62, 0.12)
  for (const e of [-1, 1]) { k.box('matte', color, 0.28, 0.9, 1.4, e * 0.76, 0.16, 0); for (const f of [-1, 1]) k.box('matte', C.dark, 0.12, 0.16, 0.12, e * 0.7, 0, f * 0.58) }
  k.solid(1.8, 1.4, 1.5)
}
/** Where the librarian is: a counter with a corner, a bell and what somebody has just given back. */
export function counter(k: Kit, { w = 6 }: { w?: number }) {
  for (const [x, z, long, deep] of [[0, 0, w, 1], [-w / 2 + 0.5, -1.4, 1, 1.8]]) {
    k.box('wood', C.wood, long, 1.3, deep, x, 0, z); k.box('matte', C.ivory, long + 0.24, 0.12, deep + 0.24, x, 1.3, z)
  }
  for (let i = 0; i < Math.round(w / 1.2); i++) k.box('wood', C.dark, 0.9, 0.85, 0.05, -w / 2 + 0.65 + i * (w - 1.3) / Math.max(1, Math.round(w / 1.2) - 1), 0.25, 0.51)
  for (let i = 0; i < 4; i++) k.box('matte', [C.paper, 0x73838c, 0x9db0b6, 0x8d8798][i], 0.8 - i * 0.06, 0.13, 0.56, w / 2 - 0.9, 1.42 + i * 0.13, 0, [0, i * 0.12, 0])
  ball(k, 'matte', C.brass, 0.14, w / 2 - 2, 1.46, 0.2)
  k.at(-w / 2 + 1.7, 1.42, 0, 0, () => lampOn(k, { power: 20 }))
  k.solid(w, 1.3, 1); k.solid(1, 1.3, 2, -w / 2 + 0.5, 0, -1.4)
}
/** The old card catalogue: small drawers with a brass handle. */
export function drawers(k: Kit, { n = 5, rows = 5 }: { n?: number; rows?: number }) {
  k.box('wood', C.wood, n * 0.62 + 0.2, rows * 0.42 + 0.7, 0.9, 0, 0, 0.45); k.box('matte', C.ivory, n * 0.62 + 0.4, 0.1, 1.05, 0, rows * 0.42 + 0.7, 0.5)
  for (let i = 0; i < n; i++) for (let j = 0; j < rows; j++) {
    const x = (i - (n - 1) / 2) * 0.62, y = 0.5 + j * 0.42; k.box('wood', k.vary(C.wood, 0.3), 0.54, 0.35, 0.06, x, y, 0.92);
    k.box('matte', C.paper, 0.26, 0.1, 0.02, x, y + 0.18, 0.96); k.box('matte', C.brass, 0.14, 0.05, 0.08, x, y + 0.07, 0.97)
  }
  k.solid(n * 0.62 + 0.4, 2, 1, 0, 0, 0.5)
}
export function globe(k: Kit, { at = [0, 0], r = 0.7, stand = false }: { at?: readonly [number, number]; r?: number; stand?: boolean }) {
  const [x, y0] = at, z = stand ? 0 : 0.55, y = stand ? 1.7 : y0 + r + 0.16
  if (stand) { drum(k, 'wood', C.dark, 0.12, 0.12, 1, x, 0.1, z, 8); drum(k, 'wood', C.wood, 0.3, 0.62, 0.16, x, 0, z, 10); k.solid(1.2, 2, 1.2) } else drum(k, 'matte', C.dark, 0.1, 0.24, 0.16, x, y0, z, 8)
  ball(k, 'matte', 0x5d93ad, r, x, y, z); ring(k, C.brass, r * 1.14, 0.035, x, y, z, [0, 0.5, 0.35])
  for (const [a, b, s] of [[0.4, 0.35, 0.8], [1.5, -0.1, 0.62], [2.7, 0.3, 0.7], [-0.9, -0.35, 0.55]]) k.box('matte', C.sage, r * s, r * s * 0.8, r * 0.16, x + Math.sin(a) * Math.cos(b) * r * 0.93, y + Math.sin(b) * r - r * s * 0.4, z + Math.cos(a) * Math.cos(b) * r * 0.93, [0, a, 0])
}
/** Rings of brass that turn around a lamp: the piece in the middle of the great hall. */
export function sphere(k: Kit, { r = 2 }: { r?: number }) {
  k.box('stone', C.lime, 2.6, 0.5, 2.6, 0, 0, 0); k.box('matte', C.ivory, 2, 0.3, 2, 0, 0.5, 0); drum(k, 'matte', C.lime, 0.6, 0.8, 1.2, 0, 0.8, 0, 8)
  const y = 2.3 + r
  for (const [i, lean] of ([[Math.PI / 2, 0, 0], [0.4, 0, 0], [0, Math.PI / 2, 0.4], [Math.PI / 2 - 0.42, 0.2, 0]] as [number, number, number][]).entries()) ring(k, C.brass, r * (1 - i * 0.045), 0.07, 0, y, 0, lean)
  ball(k, 'glow', C.amber, r * 0.24, 0, y, 0); k.box('matte', C.brass, 0.07, r * 2, 0.07, 0, y - r, 0, [0, 0, 0.4]); k.lamp(0, y + 0.6, 0, 18)
  k.solid(2.8, 5, 2.8)
}
export function plant(k: Kit, { s = 1 }: { s?: number }) {
  drum(k, 'matte', C.clay, 0.44 * s, 0.32 * s, 0.7 * s, 0, 0, 0, 8); drum(k, 'matte', 0x54453f, 0.38 * s, 0.38 * s, 0.04, 0, 0.68 * s, 0, 8)
  for (const [x, y, z, a, b] of [[0, 0.7, 0, 1.0, 0], [0.22, 1.25, 0.1, 0.78, 1], [-0.16, 1.75, -0.08, 0.6, 0], [0.1, 2.25, 0.05, 0.36, 1]]) k.box('matte', k.vary(b ? C.sage : C.moss, 0.2), a * s, 0.66 * s, a * s, x * s, y * s, z * s, [0, y, 0])
  k.solid(0.9 * s, 2, 0.9 * s)
}
export function ladder(k: Kit, { h = 4.9 }: { h?: number }) {
  for (const x of [-0.32, 0.32]) k.box('wood', C.wood, 0.1, h, 0.12, x, 0, 0, [-0.17, 0, 0])
  for (let i = 0; i < Math.floor(h / 0.62) - 1; i++) { const y = 0.5 + i * 0.62; k.box('wood', C.wood, 0.62, 0.08, 0.14, 0, y, -(y - h / 2) * 0.172) }
  k.solid(0.9, 2, 1.2)
}
export function carpet(k: Kit, { w = 6.4, d = 3.9, color = 0xffffff, plain = 0 }: { w?: number; d?: number; color?: number; plain?: number }) {
  k.box('matte', plain || 0x5b4d69, w, 0.05, d, 0, 0, 0)
  if (!plain) { k.quad('rug', color, [-w / 2, 0.07, d / 2], [w / 2, 0.07, d / 2], [w / 2, 0.07, -d / 2], [-w / 2, 0.07, -d / 2], [0, 0, 1, 1]); return }
  for (const e of [-1, 1]) if (w < d) k.box('matte', C.paper, 0.1, 0.03, d - 0.5, e * (w / 2 - 0.3), 0.045, 0);
  else k.box('matte', C.paper, w - 0.5, 0.03, 0.1, 0, 0.045, e * (d / 2 - 0.3))
}
/** A crown of lamps. It hangs from the ceiling, so only whoever is inside sees it. */
export function crown(k: Kit, { r = 2.2, from = 6 }: { r?: number; from?: number }) {
  k.inside(() => { ring(k, C.brass, r, 0.09, 0, 0, 0, [Math.PI / 2, 0, 0]); k.box('matte', C.brass, 0.06, from, 0.06, 0, 0, 0); for (let i = 0; i < 10; i++) { const a = i / 10 * Math.PI * 2; drum(k, 'glow', C.amber, 0.12, 0.2, 0.34, Math.cos(a) * r, 0.08, Math.sin(a) * r, 8) } })
}
/** A clock for a wall: its face. The hands are put by the scene, at the hour that the person chose. */
export function clock(k: Kit, { r = 0.55 }: { r?: number }) {
  k.body('matte', C.dark, new CylinderGeometry(r * 1.16, r * 1.16, 0.1, 24), 0, 0, 0.05, [Math.PI / 2, 0, 0])
  k.body('glow', 0xf3ead2, new CircleGeometry(r, 24), 0, 0, 0.11)
  ring(k, C.brass, r * 1.06, r * 0.07, 0, 0, 0.1, [0, 0, 0])
  for (let i = 0; i < 12; i++) k.box('matte', C.dark, r * 0.05, r * (i % 3 ? 0.1 : 0.2), 0.02, Math.sin(i / 6 * Math.PI) * r * 0.82, Math.cos(i / 6 * Math.PI) * r * 0.82 - r * (i % 3 ? 0.05 : 0.1), 0.115, [0, 0, -i / 6 * Math.PI])
  k.clock(r); k.keep(r * 2.4, r * 2.4, 0.1, 0, -r * 1.2, 0.1)
}
