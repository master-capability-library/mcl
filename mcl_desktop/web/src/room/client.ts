// The side of the interface: it starts the room in its own worker, watches that it answers and ends it. The interface never waits for the room.
import { lookOf } from '../look.js'
import type { Book } from '../types.js'
import type { Asked, Choice, FromRoom, Kind, Scale, ToRoom } from './messages.js'

export type Failure = 'NO_WEBGL' | 'CONTEXT_LOST' | 'INTERNAL' | 'NOT_LOADED' | 'NO_ANSWER'
export type Marks = Omit<Extract<FromRoom, { type: 'marks' }>, 'type'>
export interface RoomEvents { ready(scale: Scale, shown: number): void; picked(kind: Kind, i: number): void; hover(kind: Kind, i: number): void; marks(at: Marks): void; failed(why: Failure): void }
const START_MS = 10000, ANSWER_MS = 4000, CLICK = 5

export class Room {
  private worker: Worker
  private timer = 0
  private over = false
  private watch: ResizeObserver
  private events: RoomEvents
  private seen = () => this.send({ type: 'visible', on: !document.hidden })
  private canvas: HTMLCanvasElement

  constructor(canvas: HTMLCanvasElement, books: Book[], choice: Choice, events: RoomEvents) {
    this.events = events
    this.canvas = canvas
    this.worker = new Worker(new URL('./worker.js', import.meta.url), { type: 'module' })
    this.worker.onerror = e => { e.preventDefault(); this.fail('NOT_LOADED') }
    this.worker.onmessage = e => this.receive(e.data as FromRoom)
    this.wait(START_MS)
    const box = canvas.getBoundingClientRect(), off = canvas.transferControlToOffscreen()
    this.send({ type: 'start', canvas: off, width: box.width, height: box.height, ratio: window.devicePixelRatio, choice, books: books.map(b => ({ slot: b.slot, ...lookOf(b.id) })) }, [off])
    if (document.hidden) this.seen()
    this.watch = new ResizeObserver(([entry]) => this.send({ type: 'size', width: entry.contentRect.width, height: entry.contentRect.height, ratio: window.devicePixelRatio }))
    this.watch.observe(canvas)
    document.addEventListener('visibilitychange', this.seen)
    this.listen()
  }

  select(index: number) { this.send({ type: 'select', index }); this.ask() }
  group(index: number) { this.send({ type: 'group', index }); this.ask() }
  /** The person is on the name of something, with the pointer or with the keyboard. -1: on none. */
  point(kind: Kind, index: number) { this.send({ type: 'point', kind, index }) }
  choose(change: Partial<Choice>) {
    if (change.scale) { window.clearTimeout(this.timer); this.wait(START_MS) }                    // another place: it says that it is ready
    this.send({ type: 'choose', change })
    if (!change.scale) this.ask()
  }
  move(x: number, y: number) { this.send({ type: 'move', x, y }) }
  zoom(by: number, x = 0, y = 0) { this.send({ type: 'zoom', by, x, y }) }
  halt(next: boolean) { this.send({ type: 'stop', next }) }
  visit(asked: Asked) { this.send({ type: 'visit', asked }); this.ask() }
  alone() { this.send({ type: 'alone' }); this.ask() }

  end() {
    this.over = true
    window.clearTimeout(this.timer)
    document.removeEventListener('visibilitychange', this.seen)
    this.watch?.disconnect()
    this.worker.terminate()                                     // its memory and its graphics context go with it
  }

  ask() { this.send({ type: 'ping', n: 1 }); if (!this.timer) this.wait(ANSWER_MS) }

  /** A press that does not move is a choice; one that moves carries the picture, or turns the head. */
  private listen() {
    const c = this.canvas
    let from: { x: number; y: number; far: boolean } | null = null
    const at = (e: PointerEvent | WheelEvent) => {
      const r = c.getBoundingClientRect(); return { x: (e.clientX - r.left) / r.width * 2 - 1, y: 1 - (e.clientY - r.top) / r.height * 2 }
    }
    c.addEventListener('pointerdown', e => { if (e.button === 0) from = { x: e.clientX, y: e.clientY, far: false }; c.setPointerCapture(e.pointerId) })
    c.addEventListener('pointermove', e => {
      if (!from) { this.send({ type: 'pointer', ...at(e), click: false }); return }
      const x = e.clientX - from.x, y = e.clientY - from.y
      if (!from.far && Math.hypot(x, y) < CLICK) return
      from = { x: e.clientX, y: e.clientY, far: true }
      c.classList.add('held')
      this.move(x, y)
    })
    c.addEventListener('pointerup', e => { if (from && !from.far) { this.send({ type: 'pointer', ...at(e), click: true }); this.ask() } from = null; c.classList.remove('held') })
    c.addEventListener('pointercancel', () => { from = null; c.classList.remove('held') })
    c.addEventListener('pointerleave', () => this.send({ type: 'pointer', x: 9, y: 9, click: false }))
    c.addEventListener('wheel', e => {
      const main = c.closest('main')
      // the wheel is of the page until the scene is chosen
      if (e.ctrlKey || main && main.scrollHeight > main.clientHeight + 1 && !c.parentElement?.contains(document.activeElement)) return
      e.preventDefault()
      const { x, y } = at(e)
      this.zoom(Math.exp(-Math.max(-120, Math.min(120, e.deltaY)) * 0.0016), x, y)
    }, { passive: false })
  }

  private send(m: ToRoom, move: Transferable[] = []) { if (!this.over) this.worker.postMessage(m, move) }
  private wait(ms: number) { this.timer = window.setTimeout(() => this.fail('NO_ANSWER'), ms) }
  private fail(why: Failure) { if (!this.over) { this.end(); this.events.failed(why) } }

  private receive(m: FromRoom) {
    if (this.over) return
    if (m.type === 'ready' || m.type === 'pong') { window.clearTimeout(this.timer); this.timer = 0 }
    if (m.type === 'ready') this.events.ready(m.scale, m.shown)
    // to see that it rests, and what it costs
    else if (m.type === 'pong') Object.assign(this.canvas.dataset, { frames: String(m.frames), calls: String(m.calls), triangles: String(m.triangles), guests: String(m.guests), lit: String(m.lit), opened: String(m.opened) })
    else if (m.type === 'picked') this.events.picked(m.kind, m.index)
    else if (m.type === 'hover') this.events.hover(m.kind, m.index)
    else if (m.type === 'marks') this.events.marks(m)
    else if (m.type === 'failed') this.fail(m.reason)
  }
}
