// The agents that are really asking, as somebody who comes in: through the door, to the librarian, and to the book that they opened. Owner: campus.
//
// Nothing here starts by itself and nothing is guessed: each step was one notice of the MCP server of MCL (views/activity.ts). A question brings the
// visitor to the librarian, who looks for it; books come out only with an answer, and they are the ones of that answer. When there is nothing left to
// tell, the visitor goes out and the place is as it was. Without movement (low work, less motion, paused) nobody walks: they are where they go.
//
// Whoever moves does it little by little, and by the seconds that pass, never by the pictures that are drawn: with 20 or with 144 of them in a second they
// go the same way in the same time. The way is made once, when they start (trail): nobody else walks until they arrive, so nothing in it changes.
import { ConeGeometry, Mesh, MeshBasicMaterial, type Group } from '../../vendor/three.module.js'
import { figure, type Figure } from './figures.js'
import type { Kit } from './kit.js'
import { walk, type Feet } from './layout.js'
import type { Asked } from './messages.js'
import type { Place } from './places.js'

type Point = [number, number]
/** What the agents have in their hands: the books or the collections of an answer, and the one that was opened. */
export interface Lit { books: Set<number>; slots: Set<number>; exact: Set<number>; exactSlots: Set<number> }

const WAITING = 12                                              // notices of one visitor that wait for their turn
const SEARCH_S = 1.6, SHOW_S = 1.4, LAST_S = 5, STAY_S = 16     // looking for it, at least; showing an answer when there is something else, when there will be no more, and when nobody knows
const PATIENCE_S = 60                                           // the interface says when an answer did not come (views/activity.ts); even if it does not, nobody looks for something for ever
const APART = 0.8, NEAR = 0.7, FOLK = 0.6, SIDE = 0.45          // between two who stand, and from who walks to who stands and to the characters of the place, for each unit of their size; and from a piece of furniture
const AROUND = 2.5                                              // how many times that before somebody who stands, they start to go aside
const SLICE_S = 1 / 240                                         // the seconds between two pictures are cut in slices of this size at most
const START_S = 0.25, HURRY_S = 0.35                            // to reach their speed, or to lose it; and from walking to being in a hurry
const BRISK = 1.08                                              // so much faster than the place says: what is lost to start, to stop and in the corners, so that a walk takes about the same
const TURN = 20, SOFT = 1.7, TURN_MOST = 12                     // how quickly somebody turns to where they have to look, how softly they stop, and the most that they turn in one second (radians)
const GRAIN = 0.05, ROUND_S = 0.18, CORNER = 7                  // the way goes in pieces of this size; a corner starts these seconds before it, and it is walked slower when it would be more than these radians in one second
const EASE = 0.3                                                // from one position of a step to the next, in this part of it; with 0 they change at once
const SIGN = new ConeGeometry(0.5, 0.8, 4).rotateX(Math.PI), GLOW = new MeshBasicMaterial({ color: 0xe9c48a })          // the same amber as the frame of what they opened, lighter
const nothing = (): Lit => ({ books: new Set(), slots: new Set(), exact: new Set(), exactSlots: new Set() }), apart = (a: Point, b: Point) => Math.hypot(a[0] - b[0], a[1] - b[1])
const hold = (n: number, most: number) => Math.max(-most, Math.min(most, n)), ease = (n: number) => { const k = Math.max(0, Math.min(1, n)); return k * k * (3 - 2 * k) }, short = (a: number) => Math.atan2(Math.sin(a), Math.cos(a))

/** Where somebody looks, and how fast they are turning. */
interface Turning { turn: number; spin: number }
/** They turn by the shorter side, and start and end little by little. -> whether they are still turning */
function swing(who: Turning, to: number, seconds: number): boolean {
  const left = short(to - who.turn)
  if (Math.abs(left) < 0.002 && Math.abs(who.spin) < 0.05) { who.turn = to; who.spin = 0; return false }
  who.spin += TURN * (TURN * hold(left, SOFT * TURN_MOST / TURN) - SOFT * who.spin) * seconds
  who.turn += who.spin * seconds
  return true
}

/** A piece of the way: where it ends, where they look on it, how long it is and the most that they can run at its end. */
interface Piece { x: number; z: number; turn: number; long: number; most: number }
/** The way through some points, as somebody walks it: with round corners, and around whoever stands in it: where they are and how far from them. */
function trail(points: Point[], others: [...Point, number][], speed: number): Piece[] {
  const fine = [points[0]], out: Piece[] = []
  for (const [x, z] of points) { const [a, b] = fine[fine.length - 1], n = Math.ceil(Math.hypot(x - a, z - b) / GRAIN); for (let k = 1; k <= n; k++) fine.push([a + (x - a) * k / n, b + (z - b) * k / n]) }
  const last = fine.length - 1, wide = Math.round(speed * ROUND_S / GRAIN), sum = [[0, 0]]
  for (const [x, z] of fine) { const [a, b] = sum[sum.length - 1]; sum.push([a + x, b + z]) }
  // each point goes to the middle of the ones that are around it: a straight line stays as it is and a corner becomes a curve
  const line = fine.map((_, i): Point => { const k = Math.min(wide, i, last - i), a = sum[i - k], b = sum[i + k + 1], n = 2 * k + 1; return [(b[0] - a[0]) / n, (b[1] - a[1]) / n] })
  // whoever stands too near of it pushes it to the side where it already passes, a little more each time, and it comes back to its place little by little
  for (let again = 0, pushed = true; again < 6 && pushed; again++) {
    pushed = false
    for (const [ox, oz, near] of others) for (let i = 1; i < last; i++) {
      const far = (k: number) => Math.hypot(line[k][0] - ox, line[k][1] - oz)
      if (far(i) > near - 0.01) continue
      let best = i                                              // of the points that are too near, the nearest
      for (; i < last && far(i) < near; i++) if (far(i) < far(best)) best = i
      const [ax, az] = line[best - 1], [bx, bz] = line[best + 1], long = Math.hypot(bx - ax, bz - az) || 1, nx = (bz - az) / long, nz = (ax - bx) / long
      const side = (line[best][0] - ox) * nx + (line[best][1] - oz) * nz, much = (side < 0 ? -1 : 1) * Math.max(0, near - Math.abs(side)), wide = AROUND * near / GRAIN
      for (let k = Math.max(1, Math.floor(best - wide)); k < Math.min(last, best + wide); k++) { const part = much * ease(1 - Math.abs(k - best) / wide) * ease(Math.min(k, last - k) * GRAIN / near * 2); line[k] = [line[k][0] + nx * part, line[k][1] + nz * part] }
      pushed = true
    }
  }
  let [x, z] = line[0]
  for (const p of line) { const dx = p[0] - x, dz = p[1] - z, long = Math.hypot(dx, dz); if (long > 1e-4) { [x, z] = p; out.push({ x, z, turn: Math.atan2(dx, dz), long, most: speed }) } }
  for (let i = out.length - 1; i >= 0; i--) {                   // from the end to the start: before each place there has to be time to stop, or to be slower
    const p = out[i], next = out[i + 1]
    p.most = next ? Math.min(speed, CORNER * (p.long + next.long) / 2 / Math.max(1e-6, Math.abs(short(next.turn - p.turn))), Math.sqrt(next.most ** 2 + 2 * speed / START_S * next.long)) : 0
  }
  return out
}
/** Where they look when they are `far` from there. */
const further = (path: Piece[], far: number) => (path.find(p => (far -= p.long) < 0) ?? path[path.length - 1]).turn

/** `door`: about to come in. `way` goes from where all the ways meet to where they stand; for `door` and `leave`, to the door. `aim` is where they look when they get there.
    `rate` is how fast they go, and `pace`, how fast their time does: 1, or up to 2 in a hurry. */
interface Visitor extends Turning {
  who: number; figure: Figure; sign: Mesh; feet: Feet; way: Point[]; path: Piece[]; aim: number; rate: number; pace: number; gone: number
  queue: Asked[]; now: Asked | null; lit: Lit; doing: 'door' | 'walk' | 'search' | 'show' | 'leave'; since: number
}

export class Visits {
  private list: Visitor[] = []
  private kit: Kit | null = null
  private place: Place | null = null
  private keeper: { figure: Figure; home: number; at: Point; now: Turning } | null = null
  private at = 0                                                // the clock of the visits, in seconds: it runs only while the room draws
  private world: Group | null = null
  lit = nothing()

  get busy() { return this.list.length > 0 }
  get guests() { return this.list.length }

  /** Another place: whoever was in goes on there, already where they were going. */
  settle(kit: Kit, place: Place, folk: Figure[], world: Group) {
    Object.assign(this, { kit, place, world })
    const k = kit.folk.findIndex(p => p.kind === 'librarian')
    this.keeper = k < 0 ? null : { figure: folk[k], home: kit.folk[k].turn, at: [kit.folk[k].x, kit.folk[k].z], now: { turn: kit.folk[k].turn, spin: 0 } }
    this.list.splice(place.visit.desk.length)                   // a smaller place: there is no room for the last one
    for (const v of this.list) v.way = this.out                  // nobody has a spot yet: the first one chooses first
    for (const v of this.list) {
      if (v.doing !== 'door' && v.doing !== 'leave') { v.way = this.goal(v); this.face(v); v.turn = v.aim }
      Object.assign(v, { path: [], spin: 0, rate: 0 })          // whoever was on the way arrives with the next step
      this.stand(v, v.way[v.way.length - 1])
      this.dress(v)
    }
    this.look(0, true)
  }

  /** A notice. Whoever does not fit is not drawn: the words beside the scene have them all. */
  hear(m: Asked) {
    let v = this.list.find(v => v.who === m.who)
    if (!v) {
      if (m.did === 'left' || !this.place || this.list.length >= this.place.visit.desk.length) return
      const [x, z] = this.place.visit.enter[0]
      v = { who: m.who, figure: figure('agent', (m.who - 1) % 3), sign: new Mesh(SIGN, GLOW), feet: { x, y: 0, z }, way: this.out, path: [], turn: Math.PI, spin: 0, aim: Math.PI, rate: 0, pace: 1, gone: 0, queue: [], now: null, lit: nothing(), doing: 'door', since: 0 }
      v.figure.group.add(v.sign)
      this.stand(v, [x, z])
      this.dress(v)
      this.list.push(v)
    }
    v.queue.push(m)
    if (v.queue.length > WAITING) v.queue.shift()
  }
  clear() { for (const v of this.list) this.world?.remove(v.figure.group); this.list = []; this.show(); this.look(0, true) }

  /** `jump`: there is no movement. -> whether something has to be drawn, whether what is lit changed, and whether somebody is still on the way or turning: then the next picture is needed as soon as possible. */
  step(seconds: number, jump: boolean): { moved: boolean; relit: boolean; glides: boolean } {
    this.at += seconds
    let moved = !jump && this.look(seconds, false), relit = false                // what changes now is seen to move from the next picture on
    for (const v of [...this.list]) {                           // each of the five ends by itself or with the next notice, so nobody stays for ever
      const hurry = v.queue.length > 2 ? 2 : 1, spent = (this.at - v.since) * hurry
      if (v.doing !== 'door') moved = (jump ? this.put(v) : this.go(v, seconds, hurry)) || moved
      if (v.doing === 'walk' || v.doing === 'leave') {           // also without any way left: then they are there
        moved = true
        if (!v.path.length) relit = this.arrive(v) || relit
        continue
      }
      // they take turns to walk, so that two never meet on the way: a walk always ends
      const due = v.doing === 'door' || spent >= (v.doing === 'search' ? v.queue.length ? SEARCH_S : PATIENCE_S : !v.queue.length ? STAY_S : v.queue[0].did === 'left' ? LAST_S : SHOW_S)
      if (due && (v.doing === 'search' && v.queue[0]?.did === 'desk' || !this.list.some(o => o.doing === 'walk' || o.doing === 'leave'))) { this.next(v); moved = relit = true }
      if (!jump) moved = v.figure.step(seconds) || moved
    }
    if (relit) this.show()
    if (jump) return { moved: this.look(0, true) || moved, relit, glides: false }
    return { moved, relit, glides: !!this.keeper && this.keeper.now.turn !== this.watch || this.list.some(v => v.doing === 'walk' || v.doing === 'leave' || v.doing !== 'door' && v.turn !== v.aim) }
  }

  // --- what each one does
  private next(v: Visitor) {
    let m = v.queue.shift()
    if (!m || m.did === 'left') { v.now = null; v.lit = nothing(); this.head(v, 'leave', this.out); return }
    if (m.did === 'desk' && v.doing === 'search') {              // the answer to what the librarian was looking for
      v.now = m
      v.lit = { ...nothing(), books: new Set(m.books), slots: new Set(m.slots) }
      v.doing = 'show'
      v.since = this.at
      return
    }
    // an answer whose question was not heard: it was asked all the same
    if ((m.did === 'desk' || m.did === 'book') && v.doing !== 'search') { v.queue.unshift(m); m = { who: m.who, did: m.did === 'book' ? 'look' : 'ask', books: [], slots: [] } }
    v.now = m
    this.head(v, 'walk', this.goal(v))
  }
  /** From where they stand back to where the ways meet, and from there to the other place. */
  private head(v: Visitor, doing: 'walk' | 'leave', to: Point[]) {
    const { size, speed } = this.place!.visit, stay = to === v.way || v.doing === 'door' && doing === 'leave'
    const others = [...this.kit!.folk.filter(p => p.y < 2).map((p): [...Point, number] => [p.x, p.z, FOLK * size]), ...this.list.filter(o => o !== v && o.doing !== 'door').map((o): [...Point, number] => [o.feet.x, o.feet.z, NEAR * size])]
    v.path = stay ? [] : trail([[v.feet.x, v.feet.z], ...v.way.slice(0, -1).reverse(), ...to], others, speed * BRISK)
    if (v.doing === 'door' && v.path.length) v.turn = v.path[0].turn           // nobody has seen them yet
    v.way = to
    v.doing = doing
    v.gone = 0
    if (doing === 'walk') this.face(v); else v.aim = v.path.length ? v.path[v.path.length - 1].turn : v.turn
  }
  private arrive(v: Visitor): boolean {
    if (v.doing === 'leave') {
      while (v.queue[0]?.did === 'left') v.queue.shift()         // the end of something that had already finished
      if (v.queue.length) { this.next(v); return true }           // it asked again on its way out
      this.world?.remove(v.figure.group)
      this.list = this.list.filter(o => o !== v)
      if (!this.list.length) this.look(0, true)
      return true
    }
    const { did, books, slots } = v.now!
    if (did === 'book') { v.doing = 'show'; v.lit = { ...v.lit, exact: new Set(books), exactSlots: new Set(slots) } }
    else { v.doing = 'search'; v.lit = did === 'ask' ? nothing() : { ...v.lit, exact: new Set(), exactSlots: new Set() } }      // to open a record they keep what they had found
    v.since = this.at
    this.dress(v)
    return true
  }

  // --- where they go
  private get out(): Point[] { return [...this.place!.visit.enter].reverse() }
  private goal(v: Visitor): Point[] {
    const { desk, front, size } = this.place!.visit, m = v.now!, step = APART * size
    const taken = this.list.filter(o => o !== v && o.doing !== 'door' && o.doing !== 'leave').map(o => o.way[o.way.length - 1]), free = (p: Point) => !taken.some(t => apart(t, p) < step * 0.95)
    const ask = () => v.way.length === 1 ? v.way : [desk.find(free) ?? desk[0]]
    if (m.did !== 'book') return ask()
    // in the house each book has its place; in the other ones, the bookcases stand in the order of the collections that there are
    const { picks, groups, ground, solids, folk } = this.kit!, book = picks.find(p => p.kind === 'book' && p.index === m.books[0]), slot = m.slots[0] ?? 3, way = front[picks.some(p => p.kind === 'book') ? slot : groups.indexOf(slot)]
    if (!way) return ask()
    // there, or some steps to a side when another visitor has it
    const [middle, z] = way[way.length - 1], x = book ? Math.max(middle - 1.2, Math.min(middle + 1.2, (book.low[0] + book.high[0]) / 2)) : middle
    const clear = (a: number) => ground.some(g => a > g.x0 + SIDE && a < g.x1 - SIDE && z >= g.z0 && z <= g.z1 && g.y0 < 3) && !folk.some(p => p.y < 2 && apart([p.x, p.z], [a, z]) < step) && !solids.some(s => s.y0 < 2 && a > s.x0 - SIDE && a < s.x1 + SIDE && z > s.z0 - SIDE && z < s.z1 + SIDE)
    return [...way.slice(0, -1), [0, -1, 1, -2, 2, -3, 3].map((k): Point => [x + k * step, z]).find(p => free(p) && (p[0] === x || clear(p[0]))) ?? [x, z]]
  }
  /** Before a shelf, towards it; with the librarian, towards her. */
  private face(v: Visitor) { const [x, z] = v.way[v.way.length - 1], k = this.keeper; v.aim = v.way.length > 1 || !k ? Math.PI : Math.atan2(k.at[0] - x, k.at[1] - z) }
  /** On the way, looking to where it goes; at the end of it, turning to what they came for. -> whether something moved */
  private go(v: Visitor, seconds: number, hurry: number): boolean {
    const push = this.place!.visit.speed * BRISK / START_S, n = Math.ceil(seconds / SLICE_S)
    let moved = false
    for (let k = 0; k < n && (v.path.length || v.turn !== v.aim); k++) {
      v.pace += hold(hurry - v.pace, seconds / n / HURRY_S)
      // in a hurry they turn faster too, but not twice as fast. They look a little ahead, because it takes that long to turn
      const s = seconds / n * v.pace, quick = (1 + v.pace) / 2, to = v.path.length ? further(v.path, v.rate * v.pace * SOFT / TURN / quick) : v.aim
      moved = true
      swing(v, to, seconds / n * quick)
      if (!v.path.length) continue
      // nobody starts to walk backwards: first they turn. And they are slower before a corner and before the end
      const p = v.path[0], left = Math.hypot(p.x - v.feet.x, p.z - v.feet.z)
      v.rate = Math.min(v.rate + push * s * Math.max(0, Math.cos(short(to - v.turn))), Math.sqrt(p.most ** 2 + 2 * push * left))
      this.tread(v, v.rate * s)
    }
    if (moved) this.dress(v)
    return moved
  }
  private tread(v: Visitor, far: number) {
    while (v.path.length) {
      const { x, z } = v.path[0], dx = x - v.feet.x, dz = z - v.feet.z, d = Math.hypot(dx, dz), part = d > far ? far / d : 1
      v.feet = { ...walk(v.feet, dx * part, dz * part, this.kit!.ground, []), x: v.feet.x + dx * part, z: v.feet.z + dz * part }
      v.gone += d * part
      far -= d
      if (part < 1) return
      v.path.shift()
    }
    v.rate = 0
  }
  /** Where they go, at once. -> whether they were not there */
  private put(v: Visitor): boolean {
    if (!v.path.length && v.turn === v.aim) return false
    this.tread(v, Infinity)
    v.turn = v.aim
    v.spin = 0
    this.dress(v)
    return true
  }
  private stand(v: Visitor, [x, z]: Point) {                     // on the floor that is there; never on a gallery
    const floors = this.kit!.ground.filter(a => x >= a.x0 && x <= a.x1 && z >= a.z0 && z <= a.z1).map(a => a.y0 + (a.y1 - a.y0) * (z - a.z0) / Math.max(0.001, a.z1 - a.z0))
    v.feet = { x, y: Math.max(0, ...floors.filter(y => y < 3)), z }
  }
  /** The figure where its feet are. It goes like the other ones, from one position to the next: a step leans to one side and the next one to the other. */
  private dress(v: Visitor) {
    const g = v.figure.group, { size, sign, speed } = this.place!.visit, foot = v.path.length ? v.gone / (0.42 * size) : 0, n = Math.floor(foot), up = (k: number) => k % 2 ? 0.06 * size : 0, lean = (k: number) => k % 4 === 1 ? 0.07 : k % 4 === 3 ? -0.07 : 0
    const part = EASE ? ease((foot - n) / EASE) : 1, land = EASE ? Math.min(1, v.rate / speed / EASE) : 1, mix = (what: (k: number) => number) => (what(Math.max(0, n - 1)) * (1 - part) + what(n) * part) * land
    g.position.set(v.feet.x, v.feet.y + mix(up), v.feet.z)
    g.rotation.set(0, v.turn, mix(lean))
    g.scale.setScalar(size)
    g.visible = v.doing !== 'door'
    v.sign.visible = sign > 0
    v.sign.scale.setScalar(sign || 1)
    v.sign.position.y = 1.85 + sign * 0.5
    if (g.parent !== this.world) this.world?.add(g)
  }
  /** The librarian looks at the shelves while an answer is being looked for, and only then. */
  private get watch() { return this.list.some(v => v.doing === 'search') ? this.place!.visit.search : this.keeper!.home }
  private look(seconds: number, jump: boolean): boolean {
    const k = this.keeper
    if (!k || !this.place) return false
    const goal = this.watch, was = k.now.turn, n = Math.ceil(seconds / SLICE_S)
    if (jump) k.now = { turn: goal, spin: 0 }
    for (let i = 0; i < n && swing(k.now, goal, seconds / n); i++);
    k.figure.group.rotation.y = k.now.turn
    return k.now.turn !== was
  }
  private show() {
    this.lit = nothing()
    for (const v of this.list) for (const k of ['books', 'slots', 'exact', 'exactSlots'] as const) for (const n of v.lit[k]) this.lit[k].add(n)
  }
}
