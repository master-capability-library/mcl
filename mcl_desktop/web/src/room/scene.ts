// One place at a time, drawn only when something changed. What moves by itself (weather, people) goes with a clock of up to thirty beats a second, and not at all when it is
// paused, when the system asks for less movement, with little work or when nobody sees it. The camera, a book that comes out and whoever walks are drawn with every
// picture of the screen, and only until they get there.
import { Color, Group, InstancedMesh, Matrix4, Mesh, MeshBasicMaterial, BoxGeometry, PCFShadowMap, PointLight, Raycaster, Scene as World, Vector2, Vector3, WebGLRenderer } from '../../vendor/three.module.js'
import { ambient, lampsAt, type Air, type Ambient } from './ambient.js'
import { glint, lantern, type Lantern } from './art-lamps.js'
import { BOOKS } from './bodies.js'
import { Eye, ISO_YAW } from './camera.js'
import { bush, figure, tree, type Figure } from './figures.js'
import { Kit, type Pick, type Spot } from './kit.js'
import { walk } from './layout.js'
import type { Asked, Choice, FromRoom, Kind, ToRoom } from './messages.js'
import { PLACES, raise, type Place } from './places.js'
import { Skins } from './skins.js'
import { Visits } from './visits.js'
import { Volumes } from './volumes.js'

type Start = Extract<ToRoom, { type: 'start' }>
const RAD = Math.PI / 180, BEATS = 30, STILL_MS = 250, AMBER = 0xd9ab6c, NOTHING = { kind: 'book' as Kind, index: -1 }
const NEAR_S = 0.006, AHEAD_MS = 4                              // a picture this near to a beat is the one of the beat; and how long before the beat it is asked for: asked too soon, it comes too soon
const FIRST_S = 1 / 60, STALL_S = 0.1                           // the first step after a rest, and the most that anybody walks at once when the computer stops for a moment
const LATE_MS = 40, MOST_MS = 150, SLOW_MS = 20                 // no screen makes a picture wait the first: the one before is still being made; and see weigh()
const EDGE = new BoxGeometry(1, 1, 1), edges = new Map<string, any>()                           // of the frames: they are kept, because the last material of a kind takes its program with it

/** The outline of some points: the corners that are left when a thread goes around all of them. */
function around(points: [number, number][]): [number, number][] {
  const all = [...points].sort((a, b) => a[0] - b[0] || a[1] - b[1]), half = (list: [number, number][]) => {
    const out: [number, number][] = []
    for (const p of list) {
      while (out.length > 1) { const [a, b] = out.slice(-2); if ((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) > 1e-9) break; out.pop() }
      out.push(p)
    }
    return out.slice(0, -1)
  }
  return [...half(all), ...half(all.reverse())]
}

export class Scene {
  frames = 0
  calls = 0                                                     // the most that one picture of this place has needed, shadows included
  triangles = 0
  private world = new World()
  private renderer: WebGLRenderer
  private eye = new Eye()
  private skins = new Skins()
  private choice: Choice
  private books: Start['books']
  private width = 1
  private height = 1
  private ratio = 1
  private say: (m: FromRoom) => void
  // the place that is up now
  private place: Place = PLACES.house
  private kit = new Kit([])
  private parts: { always: Group; closed: Group } = { always: new Group(), closed: new Group() }
  private volumes: Volumes | null = null
  private air: Ambient | null = null
  private folk: Figure[] = []
  private lamps: { light: any; power: number }[] = []
  private posts: Lantern | null = null
  readonly visits = new Visits()
  private garden = new Group()
  private hands: { mesh: any; turns: number }[] = []             // of the clocks: how many turns of 12 hours each one does
  private shown = 0
  private base = 1                                              // half of the height of the first picture: how near the person is, is measured with it
  private stop = 0
  // what is chosen
  private chosen: { kind: Kind; index: number } = NOTHING
  private over: { kind: Kind; index: number } = NOTHING
  private frame = new Group()
  private unseen: any = null
  // drawing
  private on = true
  private must = false                                          // something changed: the next picture is drawn, whoever asked for it
  private asked = 0
  private askedAt = 0
  private timer: any = 0
  private last = 0                                              // when the last one was; 0 after a rest
  private pace = 1 / BEATS                                      // seconds between two beats of what moves by itself: whole beats for each jump of the weather
  private beat = 0                                              // and since the last one
  private going = false                                         // the camera, or a book, is on its way
  private gliding = false                                       // and somebody who walks or turns
  private drawn = 0                                             // when the last picture was handed over, if the last beat had one
  private late = 0                                              // how late the last pictures came, in ms: the mean
  private cost = 0                                              // and how late this one, on a computer that cannot follow; 0 where the screen is followed
  private pending = false                                       // the place is new and nobody has been told yet
  private moved = true
  private slow = 0.09
  private ray = new Raycaster()

  constructor(start: Start, gl: WebGL2RenderingContext, say: (m: FromRoom) => void) {
    this.choice = start.choice
    this.books = start.books
    this.say = say
    this.renderer = new WebGLRenderer({ canvas: start.canvas, context: gl })
    this.renderer.shadowMap.type = PCFShadowMap
    this.renderer.shadowMap.autoUpdate = false                  // the sun does not move by itself: its shadows are made again when something does
    this.renderer.info.autoReset = false
    this.renderer.shadowMap.enabled = !this.choice.low
    this.size(start.width, start.height, start.ratio)
    this.build()
  }

  // --- what the interface asks ---------------------------------------------------------------------------------
  size(width: number, height: number, ratio: number) {
    if (width < 1 || height < 1) return
    Object.assign(this, { width, height, ratio })
    this.renderer.setPixelRatio(this.choice.low ? 1 : Math.min(ratio, 2))
    this.renderer.setSize(width, height, false)
    const near = this.base / this.eye.goal.half
    this.eye.aspect = width / height
    if (!this.eye.onFoot && this.standing) { const s = this.first(); this.base = s.half; this.eye.go({ ...this.eye.goal, half: s.half / near }, true) }
    this.moved = true
    this.draw()
  }
  private get standing() { return this.parts.always.children.length > 0 }

  choose(change: Partial<Choice>) {
    const was = this.choice, now = this.choice = { ...was, ...change }
    if (now.low !== was.low) { this.renderer.shadowMap.enabled = !now.low; this.size(this.width, this.height, this.ratio) }
    if (now.scale !== was.scale) { this.chosen = this.over = NOTHING; this.build(); return }
    if (now.season !== was.season) this.sow()
    if (now.view !== was.view) { this.stop = 0; this.look(false) }
    this.breathe()
  }

  visible(on: boolean) {
    this.on = on
    if (on) { this.last = 0; this.draw(); return }
    if (this.asked) cancelAnimationFrame(this.asked)
    clearTimeout(this.timer)
    this.asked = this.timer = 0
    this.tell()
  }

  select(index: number) { this.chosen = { kind: 'book', index }; this.aim() }
  group(index: number) { this.chosen = { kind: 'group', index }; this.aim() }

  pointer(x: number, y: number, click: boolean) {
    const hit = Math.abs(x) > 1 || Math.abs(y) > 1 ? NOTHING : this.under(x, y)
    if (hit.kind !== this.over.kind || hit.index !== this.over.index) { this.over = hit; this.say({ type: 'hover', ...hit }); this.aim() }
    if (!click || hit.index < 0) return
    if (hit.kind !== 'door') { this.chosen = hit; this.aim() }
    this.say({ type: 'picked', ...hit })
  }

  /** The name of something is under the pointer, or has the focus: the thing itself is framed, as when the pointer is on it. */
  point(kind: Kind, index: number) {
    if (kind === this.over.kind && index === this.over.index) return
    this.over = { kind, index }
    this.aim()
  }

  move(x: number, y: number) {
    const g = this.eye.goal
    if (this.eye.onFoot) {
      const e = this.eye.eyes(), turn = 1.5 / this.height
      this.travel(this.eye.stand(e.x, e.y, e.z, g.yaw + x * turn, Math.max(-0.9, Math.min(0.9, g.pitch + y * turn))))
      return
    }
    const { side, up } = this.eye.sides(), u = this.eye.unit(this.height)
    this.travel(this.within({ ...g, x: g.x - side[0] * x * u + up[0] * y * u, y: g.y - side[1] * x * u + up[1] * y * u, z: g.z - side[2] * x * u + up[2] * y * u }))
  }

  zoom(by: number, x: number, y: number) {
    const g = this.eye.goal
    if (this.eye.onFoot) {
      const e = this.eye.eyes(), far = Math.log2(by) * 5 * this.place.pace, feet = walk({ x: e.x, y: e.y - this.place.eye, z: e.z }, -Math.sin(g.yaw) * far, -Math.cos(g.yaw) * far, this.kit.ground, this.kit.solids)
      this.travel(this.eye.stand(feet.x, feet.y + this.place.eye, feet.z, g.yaw, g.pitch))
      return
    }
    // what is under the pointer stays there
    const half = Math.max(this.base / 8, Math.min(this.base * 1.1, g.half / by)), { side, up } = this.eye.sides(), dx = x * this.eye.aspect * (g.half - half), dy = y * (g.half - half)
    this.travel(this.within({ ...g, half, x: g.x + side[0] * dx + up[0] * dy, y: g.y + side[1] * dx + up[1] * dy, z: g.z + side[2] * dx + up[2] * dy }))
  }

  /** The next stop of the walk; or, without `next`, how it was at the beginning. */
  halt(next: boolean) { this.stop = next ? (this.stop + 1) % this.place.stops.length : 0; this.look(false) }

  // --- the agents that are really asking (visits.ts)
  visit(asked: Asked) { this.visits.hear(asked); this.draw() }
  alone() { this.visits.clear(); this.aim() }
  /** How many books, or collections, are lit by them. */
  get lit() { const l = this.visits.lit; return this.choice.scale === 'house' ? new Set([...l.books, ...l.exact]).size : new Set([...l.slots, ...l.exactSlots]).size }
  get opened() { return this.visits.lit[this.choice.scale === 'house' ? 'exact' : 'exactSlots'].size }

  // --- the camera ------------------------------------------------------------------------------------------------
  private first() {
    const p = this.place
    if (this.choice.view !== 'top') return this.eye.fit(p.low, p.high, ISO_YAW, -p.pitch)
    const s = this.eye.fit([p.low[0], 0, p.low[2]], [p.high[0], 0, p.high[2]], 0, -90, 1.04)
    // the room that is left goes to the right, where the small map is
    return { ...s, x: s.x + (s.half * this.eye.aspect - (p.high[0] - p.low[0]) * 0.52) * 0.85 }
  }
  private look(at_once: boolean) {
    const foot = this.choice.view === 'walk', s = this.place.stops[this.stop], shot = foot ? this.eye.stand(s.x, s.y + this.place.eye, s.z, s.yaw * RAD, s.pitch * RAD) : this.first()
    if (!foot) this.base = shot.half
    this.slow = 0.13
    this.eye.go(shot, at_once || this.quiet)
    this.moved = true
    this.draw()
  }
  private travel(shot: any) { this.slow = 0.06; this.eye.go(shot, this.quiet); this.moved = true; this.draw() }
  private within(s: any) {                                       // the middle of the picture does not leave the place
    const { low, high } = this.place, hold = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v))
    return { ...s, x: hold(s.x, low[0], high[0]), y: hold(s.y, low[1] - 1, high[1]), z: hold(s.z, low[2], high[2]) }
  }
  private get quiet() { return this.choice.still || this.choice.low }

  // --- choosing ----------------------------------------------------------------------------------------------------
  private under(x: number, y: number): { kind: Kind; index: number } {
    this.ray.setFromCamera(new Vector2(x, y), this.eye.camera)
    const { origin: o, direction: d } = this.ray.ray
    let best: Pick | null = null, near = Infinity
    for (const p of this.kit.picks) {
      let [a, b] = [0, Infinity]
      for (const [k, name] of (['x', 'y', 'z'] as const).entries()) {
        const s = (p.low[k] - o[name]) / d[name], t = (p.high[k] - o[name]) / d[name]
        a = Math.max(a, Math.min(s, t)); b = Math.min(b, Math.max(s, t))
      }
      if (a <= b && a < near) { near = a; best = p }
    }
    return best ? { kind: best.kind, index: best.index } : NOTHING
  }

  private aim() {
    const is = (s: { kind: Kind; index: number }, kind: Kind, index: number) => s.kind === kind && s.index === index
    const slot = this.chosen.kind === 'group' ? this.chosen.index : this.chosen.kind === 'book' && this.chosen.index >= 0 ? this.books[this.chosen.index]?.slot ?? 3 : -1
    const lit = this.visits.lit, house = this.choice.scale === 'house'
    this.volumes?.aim(v => v.index >= 0 ? is(this.chosen, 'book', v.index) || lit.exact.has(v.index) ? 0.62 : lit.books.has(v.index) ? 0.34 : is(this.over, 'book', v.index) ? 0.2 : 0
      : v.slot === slot || lit.slots.has(v.slot) || lit.exactSlots.has(v.slot) ? 0.1 : is(this.over, 'group', v.slot) ? 0.05 : 0)
    // a frame around the shelves of the collection, or around the building, that is chosen or under the pointer
    this.unframe()
    for (const p of this.kit.picks) {
      const now = p.kind === 'group' && this.choice.scale !== 'house' && slot === p.index, near = p.kind !== 'book' && is(this.over, p.kind, p.index)
      if (now || near) this.frame.add(this.corners(p, p.kind === 'door' ? 0xf2e6c8 : BOOKS[p.index], now ? 1 : 0.6))
      // what a real agent has: always of the same colour, which no collection has
      if (house && p.kind === 'book' && lit.exact.has(p.index)) this.frame.add(this.corners({ low: [p.low[0], p.low[1], p.low[2] + 0.62], high: [p.high[0], p.high[1], p.high[2] + 0.62] }, AMBER, 1))
      if (!house && p.kind === 'group' && (lit.exactSlots.has(p.index) || lit.slots.has(p.index))) this.frame.add(this.corners({ low: p.low.map(n => n - 0.14), high: p.high.map(n => n + 0.14) }, AMBER, lit.exactSlots.has(p.index) ? 1 : 0.7))
    }
    this.renderer.shadowMap.needsUpdate = true
    this.draw()
  }
  private unframe() { for (const m of this.frame.children as any[]) m.dispose(); this.frame.clear() }
  private edge(color: number, strong: number) {
    const key = color + '/' + strong, m = edges.get(key) ?? new MeshBasicMaterial({ color: new Color(color).lerp(new Color(0xffffff), 0.25), transparent: strong < 1, opacity: strong })
    edges.set(key, m)
    return m
  }
  /** Who and what is not there yet, the visitors, their sign and the frames, goes with no size in the first picture of a place: if not, the card would get ready for them in the middle of a walk. */
  private rehearse() {
    const p = { low: [0, 0, 0], high: [1, 1, 1] }
    this.unseen = new Group().add(this.corners(p, AMBER, 1), this.corners(p, AMBER, 0.7), new Mesh(EDGE, this.edge(AMBER, 1)), ...[0, 1, 2].map(k => figure('agent', k).group))
    this.unseen.scale.setScalar(0)
    this.unseen.traverse((o: any) => { o.frustumCulled = false })
    this.world.add(this.unseen)
  }
  /** The eight corners of a box, as three short bars each. */
  private corners(p: { low: number[]; high: number[] }, color: number, strong: number) {
    const long = [0, 1, 2].map(k => p.high[k] - p.low[k]), size = Math.max(...long), bar = size * 0.012 + 0.03, m = new InstancedMesh(EDGE, this.edge(color, strong), 24)
    for (let i = 0; i < 24; i++) {
      const axis = i % 3, c = Math.floor(i / 3), at = [0, 1, 2].map(k => c >> k & 1 ? p.high[k] : p.low[k]), scale = [bar, bar, bar], arm = Math.min(long[axis] * 0.3, size * 0.12)
      scale[axis] = arm
      at[axis] += (c >> axis & 1 ? -1 : 1) * (arm / 2 - bar / 2)
      m.setMatrixAt(i, new Matrix4().makeScale(scale[0], scale[1], scale[2]).setPosition(at[0], at[1], at[2]))
    }
    return m
  }

  // --- drawing only when it is needed ----------------------------------------------------------------------------
  private draw() { this.must = true; this.next() }
  /** With the next picture of the screen. */
  private next() {
    if (!this.on || this.asked) return
    clearTimeout(this.timer)
    this.timer = 0
    this.askedAt = performance.now()
    this.asked = requestAnimationFrame(t => { const must = this.must; this.must = false; this.tick(t, must) })
  }
  /** After these ms, or before if something changes. */
  private later(ms: number) {
    if (ms < 1) this.next()
    else if (this.on && !this.asked) { clearTimeout(this.timer); this.timer = setTimeout(() => { this.timer = 0; this.next() }, ms) }
  }

  private tick(t: number, must: boolean) {
    this.asked = 0
    try { this.picture(t, must) } catch (error) { console.warn(error); this.on = false; this.say({ type: 'failed', reason: 'INTERNAL' }) }
  }
  private picture(t: number, must: boolean) {
    this.weigh()
    const since = this.last ? (t - this.last) / 1000 : FIRST_S, seconds = this.going ? Math.min(0.25, since) : Math.min(FIRST_S, since), quick = this.quiet
    this.last = t
    const books = !!this.volumes?.step(quick ? 1 : 1 - Math.exp(-seconds / 0.08)), going = this.eye.step(seconds, this.slow)
    this.going = books || going
    if (books || this.eye.settled !== true || going) this.moved = true
    let alive = false
    // one stop of the computer is not a leap of who walks; but where every picture is slow, they go as fast as anywhere
    const live = !quick && !this.choice.paused, visited = this.visits.busy ? this.visits.step(Math.min(this.gliding && this.late < SLOW_MS ? STALL_S : 1.5, since), !live) : null
    this.gliding = !!visited?.glides
    if (visited?.relit) this.aim()
    if (visited?.moved) { this.renderer.shadowMap.needsUpdate = true; alive = true }
    // the weather and the gestures keep their own time, whatever else is being drawn
    this.beat += Math.min(0.25, since)
    const beats = Math.floor((this.beat + NEAR_S) / this.pace), passed = beats * this.pace
    this.beat -= passed
    if (live && beats) { alive = !!this.air?.step(passed) || alive; for (const f of this.folk) alive = f.step(passed) || alive }
    if (this.volumes?.touched) this.renderer.shadowMap.needsUpdate = true
    if (must || books || going || alive || this.volumes?.touched) { this.render(); this.drawn = performance.now() }
    if (this.going) this.next()
    else if (this.gliding) this.later(this.cost * 4)
    // a slow computer is left alone most of the time
    else if (live) this.later(Math.max((this.pace - this.beat) * 1000 - AHEAD_MS - (performance.now() - t), this.cost * 4))
    else if (this.visits.busy) this.later(STILL_MS)
    else this.last = 0
  }
  /** Whether this computer cannot follow. To wait for the screen is not to be slow, and one stop, however long, says nothing: it is the mean of about eight pictures that does. Without a
   *  graphics card they come in pairs, one in time and one late. */
  private weigh() {
    this.cost = 0
    if (!this.drawn) return
    const now = performance.now(), took = now - this.askedAt > LATE_MS ? Math.min(MOST_MS, now - this.drawn) : 0
    this.late += (took - this.late) / 8
    if (this.late > SLOW_MS) this.cost = took
    this.drawn = 0
  }

  private render() {
    const camera = this.eye.camera
    this.parts.closed.visible = this.eye.onFoot && this.eye.now.lens > 0.3
    this.renderer.info.reset()
    this.renderer.render(this.world, camera)
    this.frames++
    if (this.unseen) {                                          // it is not of the place: the picture that is counted is the next one, with its shadows
      for (const m of this.unseen.children) m.dispose?.()
      this.world.remove(this.unseen)
      this.unseen = null
      this.renderer.shadowMap.needsUpdate = true
      this.draw()
    } else {
      this.calls = Math.max(this.calls, this.renderer.info.render.calls)
      this.triangles = Math.max(this.triangles, this.renderer.info.render.triangles)
    }
    if (this.moved) {
      this.moved = false
      const v = new Vector3(), seen = (x: number, y: number, z: number): [number, number] | null => {
        v.set(x, y, z).applyMatrix4(camera.matrixWorldInverse)
        if (v.z > -0.5 || this.eye.onFoot && -v.z > this.place.radius * 1.4) return null
        v.applyMatrix4(camera.projectionMatrix)
        return [v.x / 2 + 0.5, 0.5 - v.y / 2]
      }
      const line = (b: { low: number[]; high: number[] }) => { const all = Array.from({ length: 8 }, (_, i) => seen(...([0, 1, 2].map(k => (i >> k & 1 ? b.high : b.low)[k]) as [number, number, number]))); return all.every(p => p) ? around(all as [number, number][]) : null }
      const shape = (kind: Kind | null, index: number, b: { low: number[]; high: number[] }) => { const l = line(b); return l && l.some(([x, y]) => x > 0 && x < 1 && y > 0 && y < 1) ? [{ kind, index, line: l }] : [] }
      this.say({ type: 'marks', at: this.kit.marks.flatMap(m => { const p = seen(m.x, m.y, m.z); return p ? [{ kind: m.kind, index: m.index, x: p[0], y: p[1], hangs: m.hangs }] : [] }),
        shapes: [...this.kit.keeps.flatMap(b => shape(null, -1, b)), ...this.kit.picks.flatMap(p => p.kind === 'book' ? [] : shape(p.kind, p.index, p))] })
    }
    this.tell()
  }
  private tell() { if (this.pending) { this.pending = false; this.say({ type: 'ready', scale: this.choice.scale, shown: this.shown }) } }

  // --- the place ---------------------------------------------------------------------------------------------------
  private get sky(): Air { const { season, weather, hour, still, paused, low, theme } = this.choice; return { season, weather, hour, still: still || paused || low, low, theme } }

  private build() {
    const { scale } = this.choice, place = this.place = PLACES[scale], sky = this.sky
    this.volumes?.dispose()
    this.air?.dispose()
    for (const g of [this.parts.always, this.parts.closed]) for (const m of g.children as any[]) m.geometry.dispose()
    for (const q of this.hands) { q.mesh.geometry.dispose(); q.mesh.material.dispose() }
    this.unframe()
    this.world.clear()
    this.skins.dress(sky)
    const kit = this.kit = new Kit(this.books)
    raise(kit, place)
    this.parts = kit.finish(this.skins)
    this.volumes = new Volumes(kit.volumes)
    this.shown = kit.volumes.filter(v => v.index >= 0).length
    this.folk = kit.folk.map(p => { const f = figure(p.kind, p.seed); f.group.position.set(p.x, p.y, p.z); f.group.rotation.y = p.turn; f.group.scale.setScalar(p.size); return f })
    this.lamps = kit.lamps.filter(l => l.power).map(l => { const light = new PointLight(0xffcb8a, 1, place.radius * 0.95, 1.6); light.position.set(l.x, l.y, l.z); return { light, power: l.power } })
    this.hands = kit.clocks.flatMap(c => ([[0.55, 0.11, 1], [0.8, 0.07, 12]] as const).map(([long, wide, turns], i) => {
      const mesh = new Mesh(new BoxGeometry(c.r * wide, c.r * long, 0.03).translate(0, c.r * long * 0.4, 0), new MeshBasicMaterial({ color: 0x2f2936 }))
      mesh.position.set(c.x + Math.sin(c.turn) * i * 0.03, c.y, c.z + Math.cos(c.turn) * i * 0.03)
      mesh.rotation.set(0, c.turn, 0, 'YXZ')
      return { mesh, turns }
    }))
    this.garden = new Group()
    this.frame = new Group()
    this.air = ambient(this.world, { radius: place.radius, outside: place.outside })
    this.world.add(this.parts.always, this.parts.closed, this.volumes.group, this.garden, this.frame, ...this.folk.map(f => f.group), ...this.lamps.map(l => l.light), ...this.hands.map(q => q.mesh))
    this.visits.settle(kit, place, this.folk, this.world)
    this.sow()
    this.calls = this.triangles = this.stop = 0
    this.eye.place(place.radius)
    this.look(true)
    if (!this.quiet) this.eye.now.half *= this.eye.onFoot ? 1 : 1.12                       // it comes a little nearer as it opens
    this.breathe()
    this.aim()
    this.rehearse()
    this.last = 0                                               // the time that it took to raise the place is of nobody
    this.pending = true
    if (!this.on) this.tell()
  }

  /** What grows: each kind is drawn once for each seed and repeated by the graphics card. */
  private sow() {
    for (const m of this.garden.children as any[]) m.dispose()
    this.garden.clear()
    this.posts = null
    const by = new Map<string, Spot[]>()
    for (const p of this.kit.plants) { const key = p.kind === 'lantern' || p.kind === 'glint' ? p.kind : p.kind + p.seed; by.set(key, [...by.get(key) ?? [], p]) }
    for (const [key, spots] of by) {
      const seed = spots[0].seed, one: Group = key === 'lantern' ? (this.posts = lantern()).group : key === 'glint' ? glint() : key.startsWith('tree') ? tree(this.choice.season, seed) : bush(this.choice.season, seed)
      one.updateMatrixWorld(true)
      one.traverse((o: any) => {
        if (!o.isMesh) return
        const many = new InstancedMesh(o.geometry, o.material, spots.length)
        spots.forEach((s, i) => many.setMatrixAt(i, new Matrix4().makeRotationY(s.turn).scale(new Vector3(s.size, s.size, s.size)).setPosition(s.x, s.y, s.z).multiply(o.matrixWorld)))
        many.castShadow = o.castShadow; many.receiveShadow = o.receiveShadow
        many.frustumCulled = false
        many.renderOrder = o.renderOrder
        this.garden.add(many)
      })
    }
  }

  /** The air changed: the light, the sky, the windows and the lamps. */
  private breathe() {
    const sky = this.sky, lit = lampsAt(sky)
    this.skins.dress(sky)
    this.air?.apply(sky)
    const every = this.air?.every || 1 / BEATS
    this.pace = every / Math.max(1, Math.floor(every * BEATS + 0.01))
    this.posts?.light(lit)
    for (const l of this.lamps) l.light.intensity = l.power * this.place.power * (0.1 + 0.9 * lit)
    for (const q of this.hands) q.mesh.rotation.z = -(this.choice.hour % 12) / 12 * q.turns * 2 * Math.PI
    this.renderer.shadowMap.needsUpdate = true
    this.draw()
  }
}
