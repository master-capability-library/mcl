// The room, alone in its worker. It has no access to the page, to the host or to the library: only to the messages of messages.ts.
import type { FromRoom, ToRoom } from './messages.js'
import { Scene } from './scene.js'

const say = (m: FromRoom) => (self as any).postMessage(m)
let scene: Scene | null = null

self.addEventListener('message', (e: MessageEvent) => {
  const m = e.data as ToRoom
  try {
    if (m.type === 'start') {
      m.canvas.addEventListener('webglcontextlost', ev => { ev.preventDefault(); say({ type: 'failed', reason: 'CONTEXT_LOST' }) })
      const gl = m.canvas.getContext('webgl2', { alpha: true, depth: true, stencil: false, antialias: !m.choice.low, powerPreference: 'low-power' })
      if (!gl) { say({ type: 'failed', reason: 'NO_WEBGL' }); return }
      scene = new Scene(m, gl, say)                             // it says that it is ready with its first picture
    } else if (m.type === 'ping') say({ type: 'pong', n: m.n, frames: scene?.frames ?? 0, calls: scene?.calls ?? 0, triangles: scene?.triangles ?? 0, guests: scene?.visits.guests ?? 0, lit: scene?.lit ?? 0, opened: scene?.opened ?? 0 })
    else if (!scene) return
    else if (m.type === 'size') scene.size(m.width, m.height, m.ratio)
    else if (m.type === 'pointer') scene.pointer(m.x, m.y, m.click)
    else if (m.type === 'select') scene.select(m.index)
    else if (m.type === 'group') scene.group(m.index)
    else if (m.type === 'point') scene.point(m.kind, m.index)
    else if (m.type === 'choose') scene.choose(m.change)
    else if (m.type === 'move') scene.move(m.x, m.y)
    else if (m.type === 'zoom') scene.zoom(m.by, m.x, m.y)
    else if (m.type === 'stop') scene.halt(m.next)
    else if (m.type === 'visible') scene.visible(m.on)
    else if (m.type === 'visit') scene.visit(m.asked)
    else if (m.type === 'alone') scene.alone()
  } catch (error) { console.warn(error); say({ type: 'failed', reason: 'INTERNAL' }) }
})
