// What a building is made of: walls with openings, columns, arches, rails, stairs and roofs; and with them, the shell of a room that opens like a model and a building seen
// from outside. Each piece stands on y = 0 with its back towards -z.
import { CircleGeometry, CylinderGeometry } from '../../vendor/three.module.js'
import { ball, C, ring } from './bodies.js'
import type { Kit, Skin } from './kit.js'

type P3 = [number, number, number]
const T = 0.35, ARC = 12                                        // how thick a wall is; how many sides an arch has

// --- walls ---------------------------------------------------------------------------------------------------------------
export interface Hole { x: number; w: number; sill: number; head: number; arch?: boolean; pane?: 'outlook' | 'glass' | 'door' | ''; bars?: readonly [number, number]; frame?: number }
interface Wall { w: number; h: number; color?: number; skin?: Skin; holes?: Hole[]; trim?: number; skirt?: number }

/** What is above an arch, up to `top`, and the arch seen from below. */
function spandrel(k: Kit, skin: Skin, color: number, x: number, spring: number, r: number, top: number, deep = T, both = false) {
  for (let i = 0; i < ARC; i++) {
    const [a, b] = [Math.PI * (1 - i / ARC), Math.PI * (1 - (i + 1) / ARC)], [x0, y0, x1, y1] = [x + r * Math.cos(a), spring + r * Math.sin(a), x + r * Math.cos(b), spring + r * Math.sin(b)]
    k.quad(skin, color, [x0, y0, 0], [x1, y1, 0], [x1, top, 0], [x0, top, 0])
    k.quad(skin, color, [x0, y0, -deep], [x1, y1, -deep], [x1, y1, 0], [x0, y0, 0])
    if (both) k.quad(skin, color, [x1, y1, -deep], [x0, y0, -deep], [x0, top, -deep], [x1, top, -deep])
  }
}
function archivolt(k: Kit, color: number, x: number, spring: number, r: number, wide = 0.26, z = 0.07) {
  const at = (t: number, q: number): [number, number] => [x + q * Math.cos(t), spring + q * Math.sin(t)]
  for (let i = 0; i < ARC; i++) {
    const [a, b] = [Math.PI * (1 - i / ARC), Math.PI * (1 - (i + 1) / ARC)], [p, q, s, t] = [at(a, r), at(b, r), at(b, r + wide), at(a, r + wide)]
    k.quad('matte', color, [...p, z], [...q, z], [...s, z], [...t, z])
    k.quad('matte', color, [...t, z], [...s, z], [...s, 0], [...t, 0])
  }
  k.box('matte', color, 0.34, 0.5, 0.2, x, spring + r - 0.08, 0.06)
}

export function wall(k: Kit, { w, h, color = C.wall, skin = 'matte', holes = [], trim = C.ivory, skirt }: Wall) {
  const seen = holes.filter(o => o.pane === 'outlook'), x0 = Math.min(...seen.map(o => o.x - o.w / 2)), x1 = Math.max(...seen.map(o => o.x + o.w / 2)), y0 = Math.min(...seen.map(o => o.sill)), y1 = Math.max(...seen.map(o => o.head))
  let left = -w / 2
  const part = (a: number, b: number, low: number, high: number) => {
    if (b - a < 0.001 || high - low < 0.001) return
    k.box(skin, color, b - a, high - low, T, (a + b) / 2, low, -T / 2)
    if (skirt !== undefined && low === 0) k.box('matte', skirt, b - a, 0.42, 0.1, (a + b) / 2, 0, 0.05)
  }
  k.wall(h, () => {
    for (const o of [...holes].sort((p, q) => p.x - q.x)) {
      const a = o.x - o.w / 2, b = o.x + o.w / 2, r = o.w / 2, spring = o.arch ? o.head - r : o.head
      part(left, a, 0, h); part(a, b, 0, o.sill); part(a, b, o.head, h)
      if (o.arch) spandrel(k, skin, color, o.x, spring, r, o.head)
      left = b
    }
    part(left, w / 2, 0, h)
  })
  for (const o of holes) {
    const { x, sill, head } = o, r = o.w / 2, tall = head - sill, spring = o.arch ? head - r : head, [n, m] = o.bars ?? [2, 3], bar = o.frame ?? trim, back = -0.2
    if (o.arch) archivolt(k, trim, x, spring, r); else k.box('matte', trim, o.w + 0.5, 0.26, 0.16, x, head, 0.08)
    for (const e of [-1, 1]) k.box('matte', trim, 0.24, spring - sill, 0.14, x + e * (r + 0.12), sill, 0.07)
    if (sill > 0) k.box('matte', trim, o.w + 0.8, 0.16, 0.5, x, sill - 0.16, 0.12)
    if (o.pane === 'outlook') k.quad('outlook', 0xffffff, [x - r, sill, back], [x + r, sill, back], [x + r, head, back], [x - r, head, back], [(x - r - x0) / (x1 - x0), (sill - y0) / (y1 - y0), (x + r - x0) / (x1 - x0), (head - y0) / (y1 - y0)])
    if (o.pane === 'glass') k.quad('glass', 0xffffff, [x - r, sill, back], [x + r, sill, back], [x + r, head, back], [x - r, head, back], [0, 0, Math.max(1, Math.round(o.w / 2.4)), Math.max(1, Math.round(tall / 3))])
    if (o.pane === 'door') {
      k.box('wood', C.wood, o.w, tall, 0.12, x, sill, back);
      for (const e of [-1, 1]) {
        k.box('wood', C.dark, r - 0.3, tall * 0.42, 0.06, x + e * r / 2, sill + 0.35, back + 0.08);
        k.box('matte', C.brass, 0.1, 0.3, 0.12, x + e * 0.14, sill + tall * 0.42, back + 0.1)
      }
    }
    else if (n + m) {
      const up = (u: number) => o.arch ? spring + Math.sqrt(Math.max(0, r * r - u * u)) : head
      for (let i = 1; i < n; i++) { const u = -r + o.w * i / n; k.box('matte', bar, 0.09, up(u) - sill, 0.1, x + u, sill, back + 0.08) }
      for (let j = 1; j < m; j++) {
        const y = sill + (spring - sill) * j / (o.arch ? m - 1 : m); k.box('matte', bar, o.w, 0.09, 0.1, x, Math.min(y, spring) - 0.045, back + 0.08)
      }
    }
  }
}

export function column(k: Kit, { h = 5, r = 0.36, color = C.ivory }: { h?: number; r?: number; color?: number }) {
  k.box('matte', color, r * 3, 0.24, r * 3, 0, 0, 0); k.box('matte', color, r * 2.5, 0.16, r * 2.5, 0, 0.24, 0)
  k.body('matte', color, new CylinderGeometry(r * 0.86, r, h - 0.84, 10, 1, true), 0, 0.4 + (h - 0.84) / 2, 0)
  k.box('matte', color, r * 2.3, 0.18, r * 2.3, 0, h - 0.44, 0); k.box('matte', color, r * 3, 0.26, r * 3, 0, h - 0.26, 0)
  k.solid(r * 3, h, r * 3)
}

/** Arches on columns: n of them, the middle one at x = 0. What is above goes up to `h`. */
export function arcade(k: Kit, { n = 5, bay = 6, spring = 4.2, h = 7, r = 0.42, color = C.lime, deep = 0.7 }: { n?: number; bay?: number; spring?: number; h?: number; r?: number; color?: number; deep?: number }) {
  const from = -n * bay / 2, open = bay / 2 - r * 1.35
  for (let i = 0; i <= n; i++) k.at(from + i * bay, 0, -deep / 2, 0, () => column(k, { h: spring, r }))
  k.wall(h, () => {
    for (let i = 0; i <= n; i++) k.box('stone', color, i % n ? bay - 2 * open : bay / 2 - open + r * 1.35, h - spring, deep, from + i * bay + (i === 0 ? 1 : i === n ? -1 : 0) * ((bay / 2 - open) - (bay / 2 - open + r * 1.35) / 2), spring, -deep / 2)
    for (let i = 0; i < n; i++) {
      const x = from + (i + 0.5) * bay; spandrel(k, 'stone', color, x, spring, open, spring + open + 0.01, deep, true);
      k.box('stone', color, 2 * open, h - spring - open, deep, x, spring + open, -deep / 2)
    }
  })
  for (let i = 0; i < n; i++) archivolt(k, C.ivory, from + (i + 0.5) * bay, spring, open, 0.24)
}

export function rail(k: Kit, { w = 6, color = C.ivory }: { w?: number; color?: number }) {
  const n = Math.max(2, Math.round(w / 0.62))
  k.box('matte', color, w, 0.14, 0.34, 0, 0, 0); k.box('matte', color, w, 0.16, 0.38, 0, 0.98, 0)
  for (let i = 0; i < n; i++) k.box('matte', color, 0.17, 0.84, 0.17, -w / 2 + (i + 0.5) * w / n, 0.14, 0)
  for (const e of [-1, 1]) { k.box('matte', color, 0.44, 1.3, 0.44, e * w / 2, 0, 0) }
  k.solid(w, 1.2, 0.4)
}

/** It goes up towards -z. The last step is level with the floor above. */
export function stair(k: Kit, { w = 5, n = 10, rise = 0.4, run = 0.6, color = C.lime, sides = true, carpet = 0 }: { w?: number; n?: number; rise?: number; run?: number; color?: number; sides?: boolean; carpet?: number }) {
  const deep = n * run, high = n * rise
  for (let i = 0; i < n; i++) {
    k.box('stone', color, w, rise * (i + 1), run, 0, 0, -(i + 0.5) * run)
    k.box('matte', C.ivory, w, 0.06, 0.1, 0, rise * (i + 1) - 0.05, -i * run + 0.03)
    if (carpet) {
      k.box('matte', carpet, w * 0.5, 0.05, run + 0.02, 0, rise * (i + 1) - 0.01, -(i + 0.5) * run); k.box('matte', carpet, w * 0.5, rise, 0.05, 0, rise * i, -i * run + 0.09)
    }
  }
  k.floor(w - 0.6, deep + 1, 0, -deep / 2, high + rise * 0.4, -rise * 0.4)
  if (!sides) return
  for (const e of [-1, 1]) {
    const x = e * (w / 2 + 0.22), a = x - 0.22, b = x + 0.22, y = 1
    k.quad('stone', color, [b, 0, 0], [b, 0, -deep], [b, high + y, -deep], [b, y, 0]); k.quad('stone', color, [a, 0, -deep], [a, 0, 0], [a, y, 0], [a, high + y, -deep])
    k.quad('matte', C.ivory, [a, y, 0], [b, y, 0], [b, high + y, -deep], [a, high + y, -deep]); k.quad('stone', color, [a, 0, 0], [b, 0, 0], [b, y, 0], [a, y, 0])
    k.box('matte', C.ivory, 0.8, 1.7, 0.8, x, 0, 0.3); ball(k, 'glow', C.amber, 0.36, x, 2.05, 0.3)
    k.solid(0.44, high + 1, deep, x, 0, -deep / 2); k.solid(0.8, 1.7, 0.8, x, 0, 0.3)
  }
}

// --- the shell of a room and of a building ---------------------------------------------------------------------------------
interface Room { w: number; d: number; h: number; floor?: Skin; tint?: number; walls?: [number, number]; back?: Hole[]; left?: Hole[]; front?: Hole[]; right?: Hole[]; vault?: number; skirt?: number }

/** Two walls that are always there and two that only whoever is inside sees, like a model that opens. */
export function room(k: Kit, { w, d, h, floor = 'tiles', tint = 0xffffff, walls = [C.wall, C.wall2], back, left, front, right, vault = 0, skirt = C.dark }: Room) {
  k.box('matte', C.dark, w + T, 0.5, d, -T / 2, -0.53, 0)
  k.quad(floor, tint, [-w / 2, 0, d / 2], [w / 2, 0, d / 2], [w / 2, 0, -d / 2], [-w / 2, 0, -d / 2])
  k.floor(w - 1.2, d - 1.2)
  const side = (long: number, x: number, z: number, turn: number, color: number, holes?: Hole[]) => k.at(x, 0, z, turn * Math.PI / 2, () => {
    wall(k, { w: long, h, color, holes, skirt })
    k.box('matte', C.ivory, long, 0.24, 0.22, 0, h - 0.55, 0.11); k.box('matte', C.ivory, long, 0.12, T + 0.1, 0, h, -T / 2)
  })
  side(w, 0, -d / 2, 0, walls[0], back); side(d, -w / 2, 0, 1, walls[1], left)
  k.box('matte', walls[0], T, h, T, -w / 2 - T / 2, 0, -d / 2 - T / 2); k.box('matte', C.ivory, T + 0.05, 0.12, T + 0.05, -w / 2 - T / 2, h, -d / 2 - T / 2)
  k.inside(() => {
    side(w, 0, d / 2, 2, walls[0], front); side(d, w / 2, 0, 3, walls[1], right)
    if (!vault) {
      k.quad('wood', C.wood, [-w / 2, h, -d / 2], [w / 2, h, -d / 2], [w / 2, h, d / 2], [-w / 2, h, d / 2])
      for (let i = 1; i < Math.round(w / 3.4); i++) k.box('wood', C.dark, 0.3, 0.42, d, -w / 2 + i * w / Math.round(w / 3.4), h - 0.42, 0)
      return
    }
    const at = (i: number): [number, number] => { const t = Math.PI * i / 14; return [-d / 2 * Math.cos(t), h + vault * Math.sin(t)] }
    for (let i = 0; i < 14; i++) {
      const [z0, y0] = at(i), [z1, y1] = at(i + 1)
      k.quad('matte', i % 14 === 6 || i === 7 ? 0xdfe9ea : C.wall2, [-w / 2, y0, z0], [w / 2, y0, z0], [w / 2, y1, z1], [-w / 2, y1, z1])
      for (let r = 0; r <= 7; r++) {
        const x = -w / 2 + r * w / 7; k.quad('matte', C.ivory, [x - 0.3, y0 - 0.25, z0], [x + 0.3, y0 - 0.25, z0], [x + 0.3, y1 - 0.25, z1], [x - 0.3, y1 - 0.25, z1])
      }
      for (const e of [-1, 1]) k.quad('matte', walls[1], ...(e < 0 ? [[e * w / 2, h, z1], [e * w / 2, h, z0], [e * w / 2, y0, z0], [e * w / 2, y1, z1]] : [[e * w / 2, h, z0], [e * w / 2, h, z1], [e * w / 2, y1, z1], [e * w / 2, y0, z0]]) as [any, any, any, any])
    }
  })
}

/** Four slopes, two, or none: a terrace with its skylight. */
export function roof(k: Kit, { w, d, rise = 5, kind = 'hip', light = 0 }: { w: number; d: number; rise?: number; kind?: 'hip' | 'gable' | 'flat'; light?: number }) {
  const a = w / 2, b = d / 2, c = kind === 'hip' ? Math.max(0.5, a - b) : a
  if (kind === 'flat') {
    k.box('path', 0xffffff, w - 1, 0.1, d - 1, 0, 0, 0)
    for (const [x, z, long, deep] of [[0, -b + 0.25, w, 0.5], [0, b - 0.25, w, 0.5], [-a + 0.25, 0, 0.5, d - 1], [a - 0.25, 0, 0.5, d - 1]]) k.box('matte', C.ivory, long, 0.9, deep, x, 0, z)
    k.box('matte', C.lime, w * 0.46, 1.3, d * 0.42, 0, 0, 0);
    k.quad('glass', 0xffffff, [-w * 0.21, 1.33, d * 0.18], [w * 0.21, 1.33, d * 0.18], [w * 0.21, 1.33, -d * 0.18], [-w * 0.21, 1.33, -d * 0.18], [0, 0, 6, 2])
    k.keep(w * 0.46, 0.1, d * 0.42, 0, 1.3, 0)
    return
  }
  k.quad('roof', 0xffffff, [-a, 0, b], [a, 0, b], [c, rise, 0], [-c, rise, 0]); k.quad('roof', 0xffffff, [a, 0, -b], [-a, 0, -b], [-c, rise, 0], [c, rise, 0])
  if (kind === 'hip') {
    k.quad('roof', 0xffffff, [a, 0, b], [a, 0, -b], [c, rise, 0], [c, rise, 0]); k.quad('roof', 0xffffff, [-a, 0, -b], [-a, 0, b], [-c, rise, 0], [-c, rise, 0])
  }
  if (!light) { k.box('matte', C.graphite, c * 2 + 0.4, 0.3, 0.5, 0, rise - 0.12, 0); return }
  const y = rise * 0.62, long = c * 2 * light, wide = d * 0.17                                         // a lantern of glass on the ridge
  k.keep(long + 0.8, 2.4, wide * 2 + 0.6, 0, rise, 0)
  k.box('matte', C.ivory, long + 0.8, rise * 0.38 + 0.6, wide * 2 + 0.6, 0, y, 0)
  for (const e of [-1, 1]) k.quad('glass', 0xffffff, ...(e > 0 ? [[-long / 2, rise + 0.7, wide + 0.3], [long / 2, rise + 0.7, wide + 0.3], [long / 2, rise + 2.4, 0], [-long / 2, rise + 2.4, 0]] : [[long / 2, rise + 0.7, -wide - 0.3], [-long / 2, rise + 0.7, -wide - 0.3], [-long / 2, rise + 2.4, 0], [long / 2, rise + 2.4, 0]]) as [any, any, any, any], [0, 0, Math.round(long / 2), 1])
  for (const e of [-1, 1]) k.quad('matte', C.ivory, ...(e > 0 ? [[long / 2, rise + 0.7, wide + 0.3], [long / 2, rise + 0.7, -wide - 0.3], [long / 2, rise + 2.4, 0], [long / 2, rise + 2.4, 0]] : [[-long / 2, rise + 0.7, -wide - 0.3], [-long / 2, rise + 0.7, wide + 0.3], [-long / 2, rise + 2.4, 0], [-long / 2, rise + 2.4, 0]]) as [any, any, any, any])
}

const PLINTH = 0.9
/** Columns and a gable before a door, on their own steps. */
export function portico(k: Kit, { w = 14, n = 4, h = 10, d = 4, rise = 3 }: { w?: number; n?: number; h?: number; d?: number; rise?: number }) {
  k.box('stone', 0xb9b3a6, w + 1, PLINTH, d, 0, 0, d / 2)
  k.at(0, 0, d + 0.75 * 3, 0, () => stair(k, { w: w + 1, n: 3, rise: PLINTH / 3, run: 0.75, sides: false }))
  for (let i = 0; i < n; i++) k.at(-w / 2 + 0.9 + i * (w - 1.8) / (n - 1), PLINTH, d - 1, 0, () => column(k, { h, r: 0.6 }))
  k.at(0, PLINTH + h, 0, 0, () => {
    k.box('matte', C.ivory, w + 0.4, 0.9, d, 0, 0, d / 2 - 0.1); k.box('matte', C.ivory, w + 1, 0.25, d + 0.5, 0, 0.9, d / 2)
    const a = w / 2 + 0.5, z = d + 0.1, y = 1.15
    k.quad('stone', C.lime, [-a + 0.6, y, z], [a - 0.6, y, z], [0, y + rise - 0.25, z], [0, y + rise - 0.25, z])
    for (const e of [-1, 1]) {
      const eave: P3 = [e * (a + 0.2), y, z + 0.35], back: P3 = [e * (a + 0.2), y, 0], top: P3 = [0, y + rise, z + 0.35], ridge: P3 = [0, y + rise, 0], low = (q: P3): P3 => [q[0], q[1] - 0.35, q[2]]
      if (e > 0) { k.quad('roof', 0xffffff, eave, back, ridge, top); k.quad('matte', C.ivory, low(top), low(eave), eave, top) } else {
        k.quad('roof', 0xffffff, back, eave, top, ridge); k.quad('matte', C.ivory, low(eave), low(top), top, eave)
      }
    }
    k.body('rose', 0xffffff, new CircleGeometry(0.85, 24), 0, y + rise * 0.38, z + 0.06); ring(k, C.ivory, 0.92, 0.12, 0, y + rise * 0.38, z + 0.05, [0, 0, 0])
  })
  k.keep(w + 1, PLINTH, d + 2.25, 0, 0, d / 2 + 1.1)
  k.solid(1.6, h, 1.6, -w / 2 + 0.9, 0, d - 1); k.solid(1.6, h, 1.6, w / 2 - 0.9, 0, d - 1)
}

interface Block { w: number; d: number; h: number; skin?: Skin; color?: number; front?: Hole[]; side?: Hole[]; back?: Hole[]; roof?: 'hip' | 'gable' | 'flat'; rise?: number; light?: number; steps?: number; door?: number; chimney?: boolean }
export function block(k: Kit, { w, d, h, skin = 'stone', color = C.lime, front = [], side = [], back = [], roof: kind = 'hip', rise = 5, light = 0, steps = 0, door, chimney = false }: Block) {
  k.box('stone', 0xb9b3a6, w + 1.4, PLINTH, d + 1.4, 0, 0, 0)
  k.at(0, PLINTH, 0, 0, () => {
    const face = (long: number, x: number, z: number, turn: number, holes: Hole[]) => k.at(x, 0, z, turn * Math.PI / 2, () => wall(k, { w: long, h, skin, color, holes }))
    face(w, 0, d / 2, 0, front); face(d, w / 2, 0, 1, side); face(d, -w / 2, 0, 3, side); face(w, 0, -d / 2, 2, back)
    for (const e of [-1, 1]) for (const f of [-1, 1]) k.box('matte', C.ivory, 0.9, h, 0.9, e * (w / 2 - 0.35), 0, f * (d / 2 - 0.35))
    k.box('matte', C.ivory, w + 0.6, 0.35, d + 0.6, 0, h - 0.35, 0); k.box('matte', C.ivory, w + 1.3, 0.3, d + 1.3, 0, h, 0)
    if (kind === 'gable') for (const e of [-1, 1]) k.quad(skin, color, ...(e > 0 ? [[w / 2, h + 0.3, d / 2], [w / 2, h + 0.3, -d / 2], [w / 2, h + rise, 0], [w / 2, h + rise, 0]] : [[-w / 2, h + 0.3, -d / 2], [-w / 2, h + 0.3, d / 2], [-w / 2, h + rise, 0], [-w / 2, h + rise, 0]]) as [any, any, any, any])
    k.at(0, h + 0.3, 0, 0, () => roof(k, { w: w + 1.7, d: d + 1.7, rise, kind, light }))
    if (chimney) { k.box('brick', 0xb07f6c, 1.5, rise + 1.6, 1.5, -w * 0.26, h, -d * 0.2); k.box('matte', C.ivory, 1.9, 0.3, 1.9, -w * 0.26, h + rise + 1.6, -d * 0.2); k.keep(1.9, 2.6, 1.9, -w * 0.26, h + rise - 0.7, -d * 0.2) }
  })
  if (steps) k.at(0, 0, d / 2 + 0.7 + 3 * 0.75, 0, () => stair(k, { w: steps, n: 3, rise: PLINTH / 3, run: 0.75, sides: false }))
  k.solid(w + 1.4, h, d + 1.4)
  if (door === undefined) return
  const way = front.find(q => q.sill === 0)
  if (way) k.keep(way.w + 0.6, (way.head ?? h) + PLINTH, 0.4, way.x, 0, d / 2 + 0.2)
  if (steps) k.keep(steps, PLINTH, 2.4, 0, 0, d / 2 + 1.9)
  k.pick('door', door, w, h + rise * 0.7, d, 0, 0, 0); k.mark('door', door, 0, h + rise + 2.6, 0)
}

export function rosette(k: Kit, { r = 2 }: { r?: number }) {
  k.body('rose', 0xffffff, new CircleGeometry(r, 40), 0, 0, 0.06); ring(k, C.ivory, r + 0.12, 0.2, 0, 0, 0.06, [0, 0, 0])
  k.keep(r * 2 + 0.6, r * 2 + 0.6, 0.1, 0, -r - 0.3, 0.1)
}
export function post(k: Kit, { w = 0.7, h = 6, color = C.ivory }: { w?: number; h?: number; color?: number }) {
  k.box('matte', color, w, h, 0.3, 0, 0, 0.15); k.box('matte', color, w + 0.24, 0.3, 0.44, 0, 0, 0.2); k.box('matte', color, w + 0.3, 0.3, 0.46, 0, h - 0.3, 0.2)
}

// --- floors above the ground -----------------------------------------------------------------------------------------------------------
export function floorAt(k: Kit, { w, d }: { w: number; d: number }) { k.floor(w, d) }
export function underside(k: Kit, { w, d }: { w: number; d: number }) { k.box('matte', C.ivory, w, 0.42, d, 0, 0, 0) }
