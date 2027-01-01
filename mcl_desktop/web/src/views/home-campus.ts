// The campus as it is seen from the home page: one small picture, painted point by point with the numbers of its plan (room/layout.ts) and the light
// of its air (room/art-sky.ts). It is not the room: without Three.js, nothing moves, and it is painted once for each theme. Owner: dashboard.
// It is decoration and says no number. The only thing taken from the library is which colours the stalls have: one for each collection with a colour.
import { h } from '../dom.js'
import { mix, skyAt, type Rgb } from '../room/art-sky.js'
import { GREAT, HOUSE, LIBRARY, PLAZA, POND, SITE } from '../room/layout.js'

export const WIDE = 560, TALL = 250
type V = [number, number, number]
type Ink = (u: number, v: number) => number                      // a colour, from how far it is along each edge; -1 where there is nothing, and + GLOW if it has its own light
interface Hole { at: number; w: number; sill: number; head: number; arch?: boolean; door?: boolean }
const GLOW = 0x1000000, UP = 2.45, MIDDLE = 352, BASE = 146       // two points to the side and one down for each unit of the plan: lines without broken steps
const STONE = 0xd3ccbb, PALE = 0xece5d3, SLATE = 0x64808f, WOOD = 0x9a8290, DARK = 0x4d3f50, HEDGE = 0x5f8262, PAPER = 0xefe8d6
const STALLS = [0x3a98ce, 0x7baa45, 0xa55d96, 0x8c9aa0]
const LAWN = [0x848857, 0x918f60, 0xa0986b], LEAF = [0xc07a48, 0xa3594c, 0xd9ab63], CROWNS = [[0x9a5542, 0xbf7a47, 0xdaa561], [0x94703f, 0xb98f4e, 0xd8b973], [0x7f5a63, 0xa9767a, 0xcfa08f]], CYPRESS = [0x35564d, 0x46695a, 0x5f8468]
// Where each side looks: up, to the front, to the right, and the slopes of a roof to the front, to the right, to the back and to the left.
const SIDES: V[] = [[0, 1, 0], [0, 0, 1], [1, 0, 0], [0, 0.9, 0.44], [0.44, 0.9, 0], [0, 0.9, -0.44], [-0.44, 0.9, 0]]
const SUN: V = [-0.48, 0.7, 0.53], ORDER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5]

const rgb = (n: number): Rgb => [n >> 16 & 255, n >> 8 & 255, n & 255]
const plus = (c: number, k: number) => { const f = (n: number) => Math.max(0, Math.min(255, n + k)); return f(c >> 16 & 255) << 16 | f(c >> 8 & 255) << 8 | f(c & 255) }
const dither = (x: number, y: number) => (ORDER[(y & 3) * 4 + (x & 3)] + ORDER[(y >> 2 & 1) * 8 + (x >> 2 & 1) * 2] / 16 + 0.03) / 16      // 8 by 8, sixty-four steps
const noise = (x: number, y: number) => { let n = Math.imul(x | 0, 374761393) + Math.imul(y | 0, 668265263); n = Math.imul(n ^ n >>> 13, 1274126177); return ((n ^ n >>> 16) >>> 0) / 4294967296 }
function soft(x: number, y: number) {                            // the same, without steps
  const i = Math.floor(x), j = Math.floor(y), ease = (t: number) => t * t * (3 - 2 * t), u = ease(x - i), v = ease(y - j)
  return (noise(i, j) * (1 - u) + noise(i + 1, j) * u) * (1 - v) + (noise(i, j + 1) * (1 - u) + noise(i + 1, j + 1) * u) * v
}

/** What has been painted: for each point its colour, where it looks, how near it is and which place of the plan it is. */
class Picture {
  color = new Int32Array(WIDE * TALL).fill(-1)
  side = new Uint8Array(WIDE * TALL)
  near = new Float32Array(WIDE * TALL).fill(-1e9)
  place = new Float32Array(WIDE * TALL * 3)
  bodies: [number, number, number, number, number, number][] = [] // what gives shade: from and to, on each axis

  private put(i: number, color: number, side: number, near: number, x: number, y: number, z: number) {
    this.color[i] = color; this.side[i] = side; this.near[i] = near
    this.place[i * 3] = x; this.place[i * 3 + 1] = y; this.place[i * 3 + 2] = z
  }
  face(o: V, a: V, b: V, side: number, ink: Ink) {
    const ax = (a[0] - a[2]) * 2, ay = a[0] + a[2] - a[1] * UP, bx = (b[0] - b[2]) * 2, by = b[0] + b[2] - b[1] * UP, det = ax * by - ay * bx
    if (!det) return
    const x = MIDDLE + (o[0] - o[2]) * 2, y = BASE + o[0] + o[2] - o[1] * UP, la = Math.hypot(...a), lb = Math.hypot(...b), deep = (p: V) => p[0] + p[2] + p[1] * 0.816
    const [x0, x1] = [Math.max(0, Math.floor(x + Math.min(0, ax, bx, ax + bx))), Math.min(WIDE, Math.ceil(x + Math.max(0, ax, bx, ax + bx)))]
    const [y0, y1] = [Math.max(0, Math.floor(y + Math.min(0, ay, by, ay + by))), Math.min(TALL, Math.ceil(y + Math.max(0, ay, by, ay + by)))]
    for (let py = y0; py < y1; py++) for (let px = x0; px < x1; px++) {
      const dx = px + 0.5 - x, dy = py + 0.5 - y, s = (dx * by - dy * bx) / det, t = (ax * dy - ay * dx) / det
      if (s < 0 || s >= 1 || t < 0 || t >= 1) continue
      const near = deep(o) + s * deep(a) + t * deep(b), i = py * WIDE + px
      if (near <= this.near[i]) continue
      const c = ink(s * la, t * lb)
      if (c >= 0) this.put(i, c, side, near, o[0] + s * a[0] + t * b[0], o[1] + s * a[1] + t * b[1], o[2] + s * a[2] + t * b[2])
    }
  }
  /** A block that stands on `y`: its front, its right side and its top are what can be seen. */
  block(x: number, y: number, z: number, w: number, h: number, d: number, front: number | Ink, right: number | Ink = front, top: number | Ink = front, shade = true) {
    const ink = (k: number | Ink): Ink => typeof k === 'number' ? () => k : k
    this.face([x - w / 2, y, z + d / 2], [w, 0, 0], [0, h, 0], 1, ink(front))
    this.face([x + w / 2, y, z + d / 2], [0, 0, -d], [0, h, 0], 2, ink(right))
    this.face([x - w / 2, y + h, z + d / 2], [w, 0, 0], [0, 0, -d], 0, ink(top))
    if (shade) this.bodies.push([x - w / 2, y, z - d / 2, x + w / 2, y + h, z + d / 2])
  }
  /** Something round and uneven, such as the leaves of a tree. `tall` stretches it; `point` makes it end in a point. */
  ball(x: number, y: number, z: number, r: number, tones: number[], tall = 1, point = 0) {
    const cx = MIDDLE + (x - z) * 2, cy = BASE + x + z - y * UP, R = r * 2.83, T = R * tall
    for (let py = Math.max(0, Math.floor(cy - T)); py < Math.min(TALL, cy + T); py++) for (let px = Math.floor(cx - R); px < cx + R; px++) {
      const v = (cy - py - 0.5) / T, thin = point ? 1 - point * Math.max(0, v + 0.35) : 1, u = (px + 0.5 - cx) / R / thin, q = u * u + v * v, lump = noise((px >> 1) + 7, (py >> 1) + Math.floor(x))
      if (q > 1 - lump * 0.3 || px < 0 || px >= WIDE) continue
      const w = Math.sqrt(1 - q), up = 0.5 * w + 0.87 * v, lit = 0.42 * up - 0.46 * u + 0.25 * w + (lump - 0.5) * 0.7 + (dither(px, py) - 0.5) * 0.2, i = py * WIDE + px, near = x + z + y * 0.816 + r * 1.6 * w
      if (near > this.near[i]) this.put(i, tones[lit > 0.36 ? 2 : lit > 0.02 ? 1 : 0], 0, near, x + r * (0.7 * u + 0.6 * w), y + r * tall * up, z + r * (0.6 * w - 0.7 * u))
    }
    this.bodies.push([x - r * 0.75, y - r * tall * 0.75, z - r * 0.75, x + r * 0.75, y + r * tall * 0.6, z + r * 0.75])
  }
  drum(x: number, y: number, z: number, r: number, h: number, wall: number, top: Ink) {
    const cx = MIDDLE + (x - z) * 2, cy = BASE + x + z - (y + h) * UP, R = r * 2.83, H = h * UP
    for (let py = Math.floor(cy - R / 2); py < cy + R / 2 + H; py++) for (let px = Math.floor(cx - R); px < cx + R; px++) {
      const u = (px + 0.5 - cx) / R, v = (py + 0.5 - cy) / R * 2, i = py * WIDE + px, rim = 1 - u * u, near = x + z + (y + h) * 0.816 + r * v
      if (rim < 0 || near <= this.near[i]) continue
      if (v * v <= rim) this.put(i, top(u * r, v * r), 0, near, x + r * (u + v) * 0.7, y + h, z + r * (v - u) * 0.7)
      else if (v > 0 && py + 0.5 < cy + Math.sqrt(rim) * R / 2 + H) this.put(i, plus(wall, u * -26), 1, near, x + r * 0.7 * (1 + u), y, z + r * 0.7 * (1 - u))
    }
    this.bodies.push([x - r * 0.7, y, z - r * 0.7, x + r * 0.7, y + h, z + r * 0.7])
  }
}

// ----------------------------------------------------------------------------------------------------------------- what things are made of
/** Cut stone, with its openings: a window has a frame, a bar in the middle and another one across. */
const wall = (base: number, holes: Hole[], glass: number, top: number): Ink => (u, v) => {
  for (const o of holes) {
    const x = u - o.at, half = o.w / 2, edge = (r: number) => o.arch && v > o.head - half ? Math.hypot(x, v - o.head + half) - r : Math.max(Math.abs(x) - r, v - o.head - (r - half), o.sill - (r - half) - v)
    if (edge(half) < 0) {
      if (o.door) return plus(DARK, Math.abs(x) < 0.3 ? -12 : 14)
      return Math.abs(x) < 0.28 || Math.abs(v - o.sill - (o.head - o.sill) * 0.52) < 0.24 ? plus(PALE, -34) : plus(glass, x < 0 ? 0 : -10 - (v < (o.sill + o.head) / 2 ? 8 : 0)) + GLOW
    }
    if (edge(half + 0.6) < 0) return PALE
  }
  if (v > top - 0.9) return PALE
  if (v < 0.9) return plus(base, -20)
  const row = Math.floor(v / 1.3)
  return plus(base, Math.floor(noise(Math.floor(u / 2.4 + (row & 1) / 2), row + 90) * 16) - 8)
}
const slates = (keep: (u: number, v: number) => boolean = () => true): Ink => (u, v) => {
  if (!keep(u, v)) return -1
  const row = Math.floor(v / 1.15), at = v / 1.15 - row
  return plus(SLATE, Math.floor(noise(Math.floor(u / 1.4 + (row & 1) / 2), row + 40) * 26) - 13 - (at < 0.35 ? 16 : 0))
}
const panes = (glass: number, wide: number, deep: number): Ink => (u, v) => u < 0.6 || v < 0.6 || u > wide - 0.6 || v > deep - 0.6 ? PALE : u % 2 < 0.45 || v % 2.4 < 0.4 ? plus(PALE, -40) : plus(glass, 6) + GLOW

const inside = (x: number, z: number, [cx, cz, w, d]: number[]) => Math.abs(x - cx) < w / 2 && Math.abs(z - cz) < d / 2
const PATHS = [[GREAT.x, 18, 8, 42], [11, 15.6, 80, 6], [-29, 21, 24, 3.4], [LIBRARY.x, 3, 6, 22], [HOUSE.x, 23.5, 3, 6]]
function ground(water: Rgb): Ink {
  return (u, v) => {
    const x = u - SITE.w / 2, z = SITE.d / 2 - v, r = Math.hypot(x - PLAZA.x, z - PLAZA.z), pond = [POND.x, POND.z, POND.w, POND.d]
    if (inside(x, z, pond)) {
      if (!inside(x, z, [POND.x, POND.z, POND.w - 1.8, POND.d - 1.8])) return plus(PALE, -14)
      const k = soft(x / 3.2, z * 1.1), c = mix(water, [232, 240, 238], k > 0.72 ? 0.42 : k > 0.56 ? 0.16 : 0)
      return c[0] << 16 | c[1] << 8 | c[2]
    }
    if (r < PLAZA.r) return plus(r > 9.2 || Math.abs(r - 6.4) < 0.4 ? 0xb9ad9c : 0xcfc4b1, Math.floor(noise(Math.floor(Math.atan2(z - PLAZA.z, x - PLAZA.x) * 9), Math.floor(r / 1.6)) * 16) - 8)
    if (PATHS.some(p => inside(x, z, p))) {
      const row = Math.floor(z / 1.5)
      return plus(0xcfc7b6, Math.floor(noise(Math.floor(x / 2.2 + (row & 1) / 2), row + 20) * 22) - 13)
    }
    const k = soft(x / 7 + 40, z / 7 + 40) + (noise(Math.floor(x * 1.5), Math.floor(z * 1.5)) - 0.5) * 0.45, few = noise(Math.floor(x * 1.7) + 200, Math.floor(z * 1.7) + 200)
    return few > 0.972 ? LEAF[Math.floor(few * 1000) % 3] : LAWN[k > 0.62 ? 2 : k > 0.4 ? 1 : 0]
  }
}

// ----------------------------------------------------------------------------------------------------------------- the plan
const row = (n: number, gap: number, middle: number, how: Omit<Hole, 'at'>): Hole[] => Array.from({ length: n }, (_, i) => ({ ...how, at: middle + (i - (n - 1) / 2) * gap }))
const along = (n: number, x0: number, z0: number, x1: number, z1: number) => Array.from({ length: n }, (_, i): [number, number] => [x0 + (x1 - x0) * i / (n - 1), z0 + (z1 - z0) * i / (n - 1)])
const LAMPS: [number, number][] = [...along(3, -21, 28, -21, 38), ...along(3, -11, 28, -11, 38), ...along(4, 0, 19.4, 27, 19.4), [35, 19.4], [44, 19.4], [27, 5], [35.4, 5], [-29, 6], [-3, 5.4]]
const TREES: [number, number][] = [...along(9, -47, -36.4, 47, -36.4), ...along(6, -47.6, -26, -47.6, 34), [-41, 5], [-33, 4], [-46, 27], [-31, 36], [-40, 34], [4, 0], [20, 0], [41.5, 0], [30, 33], [38, 27], [46, 34], [47, 8], [3, 35.6], [48, -4], [27, 25]]
const HEDGES = [[-27, 7.5, 9, 1.4], [-5, 24.6, 12, 1.4], [-27, 32, 13, 1.4], [-5.6, 32, 11, 1.4], [-SITE.w / 2 + 1, 0, 1.4, 78], [0, -SITE.d / 2 + 1, 100, 1.4], ...[4, 20, 41.5].flatMap(x => [[x, -4, 13, 1.2], [x, 4, 13, 1.2], [x - 6, 0, 1.2, 8], [x + 6, 0, 1.2, 8]])]
const arched = { w: 3.6, sill: 1.6, head: 10.6, arch: true }, broad = { w: 4, sill: 1.1, head: 6.2 }, small = { w: 2.2, sill: 1.8, head: 4.2 }

function build(p: Picture, slots: number[], glass: number, water: Rgb, lit: number) {
  const earth = (u: number, v: number) => plus(v > 1.7 ? 0x6d6248 : 0x5c4a58, Math.floor(noise(Math.floor(u / 2), Math.floor(v * 1.6)) * 14) - 7)
  p.face([-SITE.w / 2, 0, SITE.d / 2], [SITE.w, 0, 0], [0, 0, -SITE.d], 0, ground(water))
  p.face([-SITE.w / 2, -2.4, SITE.d / 2], [SITE.w, 0, 0], [0, 2.4, 0], 1, earth)
  p.face([SITE.w / 2, -2.4, SITE.d / 2], [0, 0, -SITE.d], [0, 2.4, 0], 2, earth)

  { // the great library: a hipped roof with its lantern, and the portico
    const { x, z, w, d } = GREAT, over = 1.3, hip = d / 2 + over, W = w + over * 2, D = d + over * 2, h = 13, rise = 7.4, slope = Math.hypot(hip, rise), front = z + d / 2
    p.block(x, 0, z, w, h, d, wall(STONE, [...row(3, 5.6, w / 2 - 14.2, arched), { at: w / 2, w: 4.6, sill: 0, head: 10.4, arch: true }, ...row(3, 5.6, w / 2 + 14.2, arched)], glass, h), wall(STONE, row(4, 6, d / 2, arched), glass, h), SLATE)
    for (const [o, a, b, side, long] of [[[-W / 2, h, D / 2], [W, 0, 0], [0, rise, -hip], 3, W], [[W / 2, h, D / 2], [0, 0, -D], [-hip, rise, 0], 4, D], [[W / 2, h, -D / 2], [-W, 0, 0], [0, rise, hip], 5, W], [[-W / 2, h, -D / 2], [0, 0, D], [hip, rise, 0], 6, D]] as [V, V, V, number, number][])
      p.face([o[0] + x, o[1], o[2] + z], a, b, side, slates((u, v) => Math.min(u, long - u) >= v / slope * hip))
    p.bodies.push([x - w / 2 + 6, h, z - d / 2 + 6, x + w / 2 - 6, h + rise * 0.4, z + d / 2 - 6])
    p.block(x, h + rise - 2.4, z, 17, 3.4, 7, wall(STONE, [], glass, 3.4), wall(STONE, [], glass, 3.4), panes(glass, 17, 7))
    for (let k = 0; k < 3; k++) p.block(x, k * 0.35, front + 4.2 - k * 0.6, 19 - k, 0.35, 6 - k, plus(PALE, -10), plus(PALE, -24), plus(PALE, -4), false)
    for (let k = 0; k < 4; k++) p.block(x - 6.6 + k * 4.4, 1, front + 4.2, 1.1, 9.4, 1.1, PALE, plus(PALE, -16), PALE)
    p.block(x, 10.4, front + 2.4, 16, 1.5, 5, PALE, plus(PALE, -12), PALE)
    p.face([x - 8, 11.9, front + 4.9], [16, 0, 0], [0, 3.8, 0], 1, (u, v) => { const e = 8 * (1 - v / 3.8) - Math.abs(u - 8); return e < 0 ? -1 : e < 1.4 || v < 0.5 ? PALE : plus(STONE, -14) })
    p.face([x - 8, 11.9, front + 4.9], [8, 3.8, 0], [0, 0, -9], 6, slates()); p.face([x, 15.7, front + 4.9], [8, -3.8, 0], [0, 0, -9], 4, slates())
  }
  { // the library: flat, with a skylight and wide windows
    const { x, z, w, d } = LIBRARY, h = 8.6, side = wall(0xdbd8cd, row(3, 5, d / 2, broad), glass, h)
    p.block(x, 0, z, w, h, d, wall(0xdbd8cd, [...row(2, 5, w / 2 - 9.2, broad), { at: w / 2, w: 5, sill: 0, head: 6.4 }, ...row(2, 5, w / 2 + 9.2, broad)], glass, h), side,
      (u, v) => u < 0.9 || v < 0.9 || u > w - 0.9 || v > d - 0.9 ? PALE : plus(0xbdb3a4, Math.floor(noise(Math.floor(u / 2.4), Math.floor(v / 2.4) + 7) * 12) - (u < 2 || v > d - 2 ? 26 : 6)))
    p.block(x, h, z, 13, 1.4, 7, PALE, plus(PALE, -14), panes(glass, 13, 7))
    for (let k = 0; k < 2; k++) p.block(x, k * 0.35, z + d / 2 + 1 - k * 0.5, 8 - k, 0.35, 2, plus(PALE, -8), plus(PALE, -20), PALE, false)
    p.block(11.6, 0, -14, 9.4, 5.2, 1.4, wall(STONE, row(2, 4.4, 4.7, { w: 3, sill: 0, head: 4.2, arch: true, door: true }), glass, 5.2), STONE, SLATE)
  }
  { // the house: brick, a gable and a chimney
    const { x, z, w, d } = HOUSE, h = 5.4, rise = 4.8, over = 0.9, half = d / 2 + over, W = w + over * 2, brick = 0xcdaf98
    p.block(x, 0, z, w, h, d, wall(brick, [{ ...small, at: w / 2 - 4.2 }, { at: w / 2, w: 2, sill: 0, head: 4.1, door: true }, { ...small, at: w / 2 + 4.2 }], glass, h), wall(brick, [{ ...small, at: d / 2 }], glass, h), SLATE)
    p.face([x + w / 2, h, z + d / 2], [0, 0, -d], [0, rise * d / 2 / half, 0], 2, (u, v) => d / 2 - Math.abs(u - d / 2) < v / rise * half ? -1 : plus(brick, Math.floor(noise(Math.floor(u), Math.floor(v * 1.4)) * 14) - 7))
    p.face([x - W / 2, h - 0.2, z + half], [W, 0, 0], [0, rise, -half], 3, slates()); p.face([x + W / 2, h - 0.2, z - half], [-W, 0, 0], [0, rise, half], 5, slates())
    p.bodies.push([x - w / 2, h, z - d / 4, x + w / 2, h + rise * 0.7, z + d / 4])
    p.block(x - 4, h + 1.4, z - 1.4, 1.8, 5.2, 1.8, brick, plus(brick, -10), DARK)
    p.block(x, 0, z + d / 2 + 1, 4, 0.5, 2.4, PALE, plus(PALE, -14), PALE, false)
  }
  p.drum(PLAZA.x, 0, PLAZA.z, 3.9, 1.1, PALE, (u, v) => Math.hypot(u, v) > 3.2 ? PALE : plus(water[0] << 16 | water[1] << 8 | water[2], noise(Math.floor(u * 2), Math.floor(v * 2)) > 0.7 ? 34 : 0))
  p.drum(PLAZA.x, 1.1, PLAZA.z, 0.7, 2, plus(PALE, -10), () => PALE)
  p.drum(PLAZA.x, 3.1, PLAZA.z, 1.7, 0.6, PALE, () => plus(water[0] << 16 | water[1] << 8 | water[2], 26))

  for (const slot of slots) {                                    // a stall for each collection with its own colour, and one more for the others
    const x = [2, 11.4, 20.8, 42][slot], z = 9.4, colour = STALLS[slot]
    p.block(x, 0, z + 0.6, 7, 1.5, 2, WOOD, plus(WOOD, -16), (u, v) => v < 0.6 || v > 1.6 ? PAPER : noise(Math.floor(u * 1.6), 5) > 0.2 ? colour : DARK)
    for (const e of [-3.6, 3.6]) p.block(x + e, 0, z + 2.8, 0.5, 4.6, 0.5, WOOD, plus(WOOD, -14), WOOD, false)
    p.face([x - 4, 4.4, z + 3.2], [8, 0, 0], [0, 1.9, -5.6], 3, u => Math.floor(u) & 1 ? PAPER : colour)
    p.face([x - 4, 3.6, z + 3.2], [8, 0, 0], [0, 0.9, 0], 1, u => Math.floor(u) & 1 ? plus(PAPER, -10) : plus(colour, -14))
    p.bodies.push([x - 4, 4.4, z - 2.4, x + 4, 5.6, z + 3.2])
  }
  for (const [x, z, w, d] of HEDGES) p.block(x, 0, z, w, 1.5, d, (u, v) => plus(HEDGE, noise(Math.floor(u * 1.4), Math.floor(v * 2)) > 0.6 ? -14 : -4), plus(HEDGE, -16), (u, v) => plus(HEDGE, noise(Math.floor(u * 1.4), Math.floor(v * 1.4)) > 0.55 ? 14 : 4))
  TREES.forEach(([x, z], i) => {
    const kind = noise(i + 3, 17), size = 0.88 + noise(i, 23) * 0.3
    if (kind < 0.3) { p.block(x, 0, z, 0.8, 1.6, 0.8, DARK, DARK, DARK, false); p.ball(x, 5.6 * size, z, 1.9 * size, CYPRESS, 2.5, 0.62); return }
    const tones = CROWNS[kind > 0.86 ? 2 : i % 2]
    p.block(x, 0, z, 0.9, 4, 0.9, 0x7a5b52, 0x5f4649, DARK, false)
    p.ball(x, 6.2 * size, z, 3.4 * size, tones, 0.86); p.ball(x + 1.7, 5 * size, z + 0.9, 2.2 * size, tones); p.ball(x - 1.2, 5.1 * size, z + 1.7, 2 * size, tones)
  })
  for (const [x, z] of LAMPS) { p.block(x, 0, z, 0.5, 4.4, 0.5, 0x36454d, 0x2c3940, DARK, false); p.block(x, 4.4, z, 1, 1.1, 1, lit > 0.3 ? 0xffe2a0 + GLOW : PALE, lit > 0.3 ? 0xf2c47e + GLOW : plus(PALE, -20), 0x36454d, false) }
}

// ----------------------------------------------------------------------------------------------------------------- the light
/** Every point of the picture, four numbers each. The sky goes away point by point to the left and below: there the page has its own ground, and its words. */
export function campus(theme: 'dark' | 'light', slots: number[]): Uint8ClampedArray {
  const night = theme === 'dark', sky = skyAt({ season: 'autumn', weather: 'clear', hour: night ? 19 : 10, still: true, low: true, theme }), p = new Picture(), out = new Uint8ClampedArray(WIDE * TALL * 4)
  const water = mix(sky.bands[1], [58, 104, 132], night ? 0.35 : 0.5).map(Math.round) as Rgb
  build(p, slots.filter(n => n in STALLS), night ? 0xf6d08c : 0xb9d6e4, water, sky.lamps)
  const above = sky.above.map(n => n / 255 * sky.fill * (night ? 0.47 : 0.42)), key = sky.key.map(n => n / 255 * sky.power * (night ? 0.42 : 0.3)), [gx, gy, gz] = SUN, bodies = new Float32Array(p.bodies.flat())
  const shaded = (x: number, y: number, z: number) => {          // is there something between this place and the sun?
    for (let k = 0; k < bodies.length; k += 6) {
      if (y >= bodies[k + 4]) continue
      const x0 = (bodies[k + 3] - x) / gx, x1 = (bodies[k] - x) / gx, y0 = (bodies[k + 1] - y) / gy, y1 = (bodies[k + 4] - y) / gy, z0 = (bodies[k + 2] - z) / gz, z1 = (bodies[k + 5] - z) / gz
      if (x0 < 0 && y0 < 0 && z0 < 0) continue                   // it is inside of it
      if (Math.max(x0, y0, z0, 0.15) < Math.min(x1, y1, z1)) return true
    }
    return false
  }
  // Where the lamps reach, counted once for each place of the ground.
  const wide = SITE.w + 1, warmth = new Float32Array(wide * (SITE.d + 1))
  if (sky.lamps > 0.3) for (const [x, z] of LAMPS) for (let v = -7; v <= 7; v++) for (let u = -7; u <= 7; u++) {
    const at = (Math.round(z) + v + SITE.d / 2) * wide + Math.round(x) + u + SITE.w / 2, far = Math.hypot(u, v)
    if (far < 7 && Math.abs(x + u) <= SITE.w / 2 && Math.abs(z + v) <= SITE.d / 2) warmth[at] += (1 - far / 7) ** 2 * 0.9
  }
  for (let y = 0; y < TALL; y++) for (let x = 0; x < WIDE; x++) {
    const i = y * WIDE + x, c = p.color[i], d = dither(x, y)
    let done: number[]
    if (c < 0) {
      const drift = soft(x / 46 + 11, y / 15 + 5) * 0.7 + soft(x / 17, y / 7 + 70) * 0.3 - 0.5              // it goes away as clouds do, not along a line
      if (Math.min((x - 96) / 92 + drift * 1.7, (TALL - 8 - y) / 74 + drift * 0.9, (WIDE - 13 - x) / 26 + drift, (WIDE - 14 - x) / 9) < d) continue
      const at = Math.min(3.99, Math.max(0, y / (TALL * 0.9) * 4 + (d - 0.5) * 0.9)), band = Math.floor(at), base = mix(sky.bands[band], sky.bands[Math.min(4, band + 1)], Math.round((at - band) * 2) / 2)
      const high = soft(x / 62 + 3, y / 17 + 9) * 0.62 + soft(x / 23 + 40, y / 8 + 3) * 0.38 + (d - 0.5) * 0.1 - Math.abs(y - 62) / 420
      done = high > 0.56 ? mix(sky.bands[4], [240, 236, 226], night ? 0.1 : 0.45) : high > 0.5 ? mix(base, sky.bands[4], 0.55) : base
    } else if (c >= GLOW) done = rgb(c - GLOW)
    else {
      const [px, py, pz] = [p.place[i * 3], p.place[i * 3 + 1], p.place[i * 3 + 2]], n = SIDES[p.side[i]], face = n[0] * SUN[0] + n[1] * SUN[1] + n[2] * SUN[2]
      const sun = face > 0 && !shaded(px + n[0] * 0.3, py + n[1] * 0.3, pz + n[2] * 0.3) ? face * 1.12 : 0, open = 0.78 + 0.22 * n[1] + 0.1 * n[2]
      const warm = Math.round(Math.min(1, py < 9 ? warmth[Math.round(pz + SITE.d / 2) * wide + Math.round(px + SITE.w / 2)] * (1 - py / 9) : 0) * 4 + (d - 0.5) * 0.9) / 4
      // an edge against something that is behind: a darker line holds the shape
      const most = p.near[i] + 5, edge = p.near[i - 1] > most || p.near[i + 1] > most || p.near[i - WIDE] > most ? 0.8 : 1
      done = [(c >> 16 & 255) * edge * (above[0] * open + key[0] * sun + warm), (c >> 8 & 255) * edge * (above[1] * open + key[1] * sun + warm * 0.74), (c & 255) * edge * (above[2] * open + key[2] * sun + warm * 0.4)]
    }
    out.set([done[0], done[1], done[2], 255], i * 4)
  }
  return out
}

const made = new Map<string, Uint8ClampedArray>()               // two at most for each library, so that coming back to the page costs nothing
/** The picture in the page: a single element. It is painted after the words are seen, and it is not smoothed: each point is a square. */
export function view(theme: 'dark' | 'light', slots: number[]) {
  const element = h('canvas', { class: 'vista', width: String(WIDE), height: String(TALL), 'aria-hidden': 'true' }), pen = element.getContext('2d')
  let now = theme
  const paint = (t: 'dark' | 'light') => {
    now = t
    window.setTimeout(() => {
      if (t !== now || !pen) return
      const key = `${t} ${slots}`, points = made.get(key) ?? campus(t, slots), image = pen.createImageData(WIDE, TALL)
      if (made.size > 3) made.clear()
      made.set(key, points)
      image.data.set(points)
      pen.putImageData(image, 0, 0)
      element.dataset.painted = t
    })
  }
  return { element, paint }
}
