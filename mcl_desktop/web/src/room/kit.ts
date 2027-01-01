// The builder of the four places. A piece adds boxes, slopes and drums to it; at the end everything with the same material is one mesh, so a hall
// with thousands of boxes costs a few draw calls. It also keeps what is not geometry: books, lamps, people, plants, what can be chosen and what
// stops whoever walks. It knows nothing of the library: a book is a size and a colour.
import { BufferGeometry, Color, Float32BufferAttribute, Group, Matrix4, Mesh, Vector3 } from '../../vendor/three.module.js'
import type { Kind } from './figures.js'
import type { Area, Solid } from './layout.js'
import type { Skins } from './skins.js'

/** What is repeated in the garden. `glint` is the light of a lamp post on the water beside it. */
export type Plant = 'tree' | 'bush' | 'lantern' | 'glint'
export type Skin = 'matte' | 'wood' | 'stone' | 'brick' | 'roof' | 'tiles' | 'path' | 'grass' | 'water' | 'glass' | 'rose' | 'outlook' | 'rug' | 'glow'
type P3 = [number, number, number]
/** How many units one repetition of each texture covers: all of them have about the same number of points for each unit. */
const COVERS: Record<Skin, [number, number]> = { matte: [1, 1], wood: [2, 1], stone: [6, 4], brick: [4.5, 4.5], roof: [4.4, 4.4], tiles: [2, 2], path: [5, 5], grass: [11, 11], water: [6, 6], glass: [1, 1], rose: [1, 1],
  outlook: [1, 1], rug: [1, 1], glow: [1, 1] }
const FACES: [P3, P3, P3][] = [[[1, 0, 0], [0, 0, -1], [0, 1, 0]], [[-1, 0, 0], [0, 0, 1], [0, 1, 0]], [[0, 1, 0], [1, 0, 0], [0, 0, -1]], [[0, -1, 0], [1, 0, 0], [0, 0, 1]], [[0, 0, 1], [1, 0, 0], [0, 1, 0]], [[0, 0, -1], [-1, 0, 0], [0, 1, 0]]]

interface Pile { at: number[]; normal: number[]; color: number[]; uv: number[]; index: number[] }
export interface Volume { matrix: any; width: number; height: number; slot: number; band: number; index: number; shade: number }          // index: the book it stands for, or -1
export interface Pick { kind: 'book' | 'group' | 'door'; index: number; low: P3; high: P3 }
export interface Spot { x: number; y: number; z: number; turn: number; size: number; seed: number }

export class Kit {
  volumes: Volume[] = []
  picks: Pick[] = []
  solids: Solid[] = []
  ground: Area[] = []
  lamps: { x: number; y: number; z: number; power: number }[] = []
  folk: (Spot & { kind: Kind })[] = []
  plants: (Spot & { kind: Plant })[] = []
  clocks: { x: number; y: number; z: number; turn: number; r: number }[] = []
  marks: { kind: 'group' | 'door'; index: number; x: number; y: number; z: number; hangs: boolean }[] = []
  keeps: { low: P3; high: P3 }[] = []
  books: { slot: number | null; width: number; height: number; band: number }[]
  groups: number[]                                              // the collections that there are: 0, 1, 2 and 3 for the others
  private frame = new Matrix4()
  private turned = 0
  private closed = false
  private rise = 0
  private piles = new Map<string, Pile>()
  private count = 0

  constructor(books: Kit['books']) {
    this.books = books
    this.groups = [...new Set(books.map(b => b.slot ?? 3))].sort()
  }

  /** Draws in a place of its own: x, y, z and a turn in radians. */
  at(x: number, y: number, z: number, turn: number, draw: () => void) {
    const before = this.frame, was = this.turned
    this.frame = before.clone().multiply(new Matrix4().makeRotationY(turn).setPosition(x, y, z))
    this.turned = was + turn
    draw()
    this.frame = before
    this.turned = was
  }
  /** What is only there for whoever stands inside: the near walls and the ceiling, which would hide the place from outside. */
  inside(draw: () => void) { const was = this.closed; this.closed = true; draw(); this.closed = was }
  /** The parts of one wall share their shade: darker at its foot and even from one part to the next, `high` units up. */
  wall(high: number, draw: () => void) { this.rise = high; draw(); this.rise = 0 }
  private shade(y: number, otherwise: number) { return this.rise ? 0.78 + 0.22 * Math.min(1, Math.max(0, y / this.rise)) : otherwise }
  /** A number from 0 to 1, always the same one in the same place of the plan: nothing here is by chance. */
  chance() { let n = Math.imul(++this.count ^ 0x9e3779b9, 0x85ebca6b); n ^= n >>> 13; n = Math.imul(n, 0xc2b2ae35); n ^= n >>> 16; return (n >>> 0) / 4294967296 }
  /** Draws something of which there may be more or fewer, and goes on as if there had been `n`: a library with one more book does not change the papers on the table. */
  as(n: number, draw: () => void) { const from = this.count; draw(); this.count = from + n }
  /** The same colour, a little lighter or darker: two boards are never the same. */
  vary(color: number, much = 0.09) { return new Color(color).multiplyScalar(1 - much / 2 + this.chance() * much) }

  private pile(skin: Skin): Pile {
    const key = (this.closed ? '1' : '0') + skin
    let p = this.piles.get(key)
    if (!p) this.piles.set(key, p = { at: [], normal: [], color: [], uv: [], index: [] })
    return p
  }

  /** A box that stands on y. Its sides are a little darker below: it is what makes it stand on something. */
  box(skin: Skin, color: number | Color, w: number, h: number, d: number, x: number, y: number, z: number, lean?: P3) {
    const p = this.pile(skin), c = new Color(color as any), [su, sv] = COVERS[skin], half = [w / 2, h / 2, d / 2], low = h > 0.8 ? 0.8 : 0.92, along = skin === 'wood' && h > w && h > d
    const turn = lean && new Matrix4().makeRotationX(lean[0]).multiply(new Matrix4().makeRotationY(lean[1])).multiply(new Matrix4().makeRotationZ(lean[2]))
    for (const [n, a, b] of FACES) {
      const first = p.at.length / 3, normal = new Vector3(...n)
      if (turn) normal.transformDirection(turn)
      normal.transformDirection(this.frame)
      for (const [i, j] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) {
        const q = n.map((_, k) => (n[k] + a[k] * i + b[k] * j) * half[k]), v = new Vector3(q[0], q[1], q[2])
        if (turn) v.applyMatrix4(turn)
        v.x += x; v.y += y + h / 2; v.z += z
        const s = this.shade(v.y, n[1] > 0 || q[1] > 0 ? 1 : low)
        let u = n[0] ? q[2] + z : q[0] + x, t = n[1] ? q[2] + z : q[1] + y
        if (along && !n[1]) [u, t] = [t, u]
        v.applyMatrix4(this.frame)
        p.at.push(v.x, v.y, v.z); p.normal.push(normal.x, normal.y, normal.z); p.color.push(c.r * s, c.g * s, c.b * s); p.uv.push(u / su, t / sv)
      }
      p.index.push(first, first + 1, first + 2, first, first + 2, first + 3)
    }
  }

  /** Four corners against the clock, seen from outside. `fits` puts that part of the texture in it;
  without it, the texture goes by units and follows from one piece to the next. */
  quad(skin: Skin, color: number | Color, a: P3, b: P3, c: P3, d: P3, fits?: [number, number, number, number]) {
    const p = this.pile(skin), tint = new Color(color as any), [su, sv] = COVERS[skin], corners = [a, b, c, d].map(q => new Vector3(...q)), first = p.at.length / 3
    const along = corners[1].clone().sub(corners[0]).normalize(), n = along.clone().cross(corners[2].clone().sub(corners[0])).normalize(), up = n.clone().cross(along), out = n.clone().transformDirection(this.frame)
    const lay = fits && [[fits[0], fits[1]], [fits[2], fits[1]], [fits[2], fits[3]], [fits[0], fits[3]]]
    corners.forEach((q, k) => {
      const uv = lay ? lay[k] : [q.dot(along) / su, q.dot(up) / sv], s = this.shade(q.y, 1)
      q.applyMatrix4(this.frame)
      p.at.push(q.x, q.y, q.z); p.normal.push(out.x, out.y, out.z); p.color.push(tint.r * s, tint.g * s, tint.b * s); p.uv.push(uv[0], uv[1])
    })
    p.index.push(first, first + 1, first + 2, first, first + 2, first + 3)
  }

  /** Any other body of Three.js, moved to x, y, z. Its flat tops follow the texture by units, like everything else. */
  body(skin: Skin, color: number | Color, geometry: any, x: number, y: number, z: number, lean: P3 = [0, 0, 0]) {
    const p = this.pile(skin), c = new Color(color as any), first = p.at.length / 3, at = geometry.attributes.position, normal = geometry.attributes.normal, uv = geometry.attributes.uv, [su, sv] = COVERS[skin]
    const m = this.frame.clone().multiply(new Matrix4().makeRotationX(lean[0]).multiply(new Matrix4().makeRotationY(lean[1])).multiply(new Matrix4().makeRotationZ(lean[2])).setPosition(x, y, z)), v = new Vector3()
    for (let i = 0; i < at.count; i++) {
      v.fromBufferAttribute(at, i).applyMatrix4(m); p.at.push(v.x, v.y, v.z)
      const [east, south] = [v.x, v.z]
      v.fromBufferAttribute(normal, i).transformDirection(m); p.normal.push(v.x, v.y, v.z)
      p.color.push(c.r, c.g, c.b)
      if (su > 1 && v.y > 0.9) p.uv.push(east / su, -south / sv); else p.uv.push(uv.getX(i), uv.getY(i))
    }
    for (let i = 0; i < geometry.index.count; i++) p.index.push(first + geometry.index.getX(i))
    geometry.dispose()
  }

  // --- what is not geometry ----------------------------------------------------------------------------------------
  point(x: number, y: number, z: number): P3 { const v = new Vector3(x, y, z).applyMatrix4(this.frame); return [v.x, v.y, v.z] }
  private span(w: number, h: number, d: number, x: number, y: number, z: number): [P3, P3] {
    const [a, b] = [this.point(x - w / 2, y, z - d / 2), this.point(x + w / 2, y + h, z + d / 2)], [c, e] = [this.point(x + w / 2, y, z - d / 2), this.point(x - w / 2, y, z + d / 2)]
    const all = [a, b, c, e], side = (f: (...n: number[]) => number, k: number) => f(...all.map(q => q[k]))
    return [[side(Math.min, 0), side(Math.min, 1), side(Math.min, 2)], [side(Math.max, 0), side(Math.max, 1), side(Math.max, 2)]]
  }
  /** A floor for whoever walks. With two heights it is a flight of stairs: y0 behind and y1 in front, and it cannot be turned. */
  floor(w: number, d: number, x = 0, z = 0, y0 = 0, y1 = y0) {
    const [low, high] = this.span(w, 0, d, x, 0, z); this.ground.push({ x0: low[0], x1: high[0], z0: low[2], z1: high[2], y0: low[1] + y0, y1: low[1] + y1 })
  }
  /** Whoever walks goes around it. */
  solid(w: number, h: number, d: number, x = 0, y = 0, z = 0) {
    const [low, high] = this.span(w, h, d, x, y, z); this.solids.push({ x0: low[0], y0: low[1], z0: low[2], x1: high[0], y1: high[1], z1: high[2] })
  }
  pick(kind: Pick['kind'], index: number, w: number, h: number, d: number, x: number, y: number, z: number) {
    const [low, high] = this.span(w, h, d, x, y, z); this.picks.push({ kind, index, low, high })
  }
  /** Where the name of a collection or of a building goes: only the first place counts. */
  mark(kind: 'group' | 'door', index: number, x: number, y: number, z: number, hangs = false) {
    if (this.marks.some(m => m.kind === kind && m.index === index)) return
    const [a, b, c] = this.point(x, y, z)
    this.marks.push({ kind, index, x: a, y: b, z: c, hangs })
  }
  /** What gives the place its character, or lets somebody in: no name goes over it. */
  keep(w: number, h: number, d: number, x = 0, y = 0, z = 0) { const [low, high] = this.span(w, h, d, x, y, z); this.keeps.push({ low, high }) }
  clock(r: number) { const [x, y, z] = this.point(0, 0, 0.12); this.clocks.push({ x, y, z, turn: this.turned, r }) }
  lamp(x: number, y: number, z: number, power: number) { const [a, b, c] = this.point(x, y, z); this.lamps.push({ x: a, y: b, z: c, power }) }
  person(kind: Kind, x: number, y: number, z: number, turn: number, size = 1.45, seed = 0) {
    const [a, b, c] = this.point(x, y, z); this.folk.push({ kind, x: a, y: b, z: c, turn: turn + this.turned, size, seed })
  }
  plant(kind: Plant, x: number, z: number, size: number, y = 0) {
    const [a, b, c] = this.point(x, y, z), still = kind === 'lantern' || kind === 'glint'
    this.plants.push({ kind, x: a, y: b, z: c, turn: still ? 0 : this.chance() * 6.28, size: still ? size : size * (0.86 + this.chance() * 0.3), seed: this.plants.length % 3 })
  }
  volume(width: number, height: number, slot: number, x: number, y: number, z: number, more: { band?: number; index?: number; lean?: number } = {}) {
    const matrix = this.frame.clone().multiply(new Matrix4().makeRotationZ(more.lean ?? 0).setPosition(x, y, z))
    this.volumes.push({ matrix, width, height, slot, band: more.band ?? 0, index: more.index ?? -1, shade: 0.84 + this.chance() * 0.3 })
  }

  /** One mesh for each material: what is always there and what is only there for whoever is inside. */
  finish(skins: Skins): { always: Group; closed: Group } {
    const out = { always: new Group(), closed: new Group() }
    for (const [key, p] of this.piles) {
      const g = new BufferGeometry(), skin = key.slice(1) as Skin, mesh = new Mesh(g, skins.of(skin))
      g.setAttribute('position', new Float32BufferAttribute(p.at, 3)); g.setAttribute('normal', new Float32BufferAttribute(p.normal, 3))
      g.setAttribute('color', new Float32BufferAttribute(p.color, 3)); g.setAttribute('uv', new Float32BufferAttribute(p.uv, 2))
      g.setIndex(p.index)
      mesh.castShadow = key[0] === '0' && !['glow', 'glass', 'rose', 'outlook', 'grass', 'water'].includes(skin)      // the ceiling would leave the room without sun
      mesh.receiveShadow = true
      ;(key[0] === '0' ? out.always : out.closed).add(mesh)
    }
    this.piles.clear()
    return out
  }
}
