// One camera with seven numbers for the three ways of looking. From outside it is flat (parallel lines stay parallel) and on foot it has perspective. Between
// both, the same numbers move and the picture goes through a very long lens, so that there is no jump when it stops being flat.
import { OrthographicCamera, PerspectiveCamera, Quaternion, Vector3 } from '../../vendor/three.module.js'

/** What is in the middle of the picture, from where it is seen, half of the height that is seen there, and the lens: the tangent of half its angle. */
export interface Shot { x: number; y: number; z: number; yaw: number; pitch: number; half: number; lens: number }
type P3 = [number, number, number]
const FLAT = 0.012, OPEN = Math.tan(31 * Math.PI / 180), RAD = Math.PI / 180, KEYS = ['x', 'y', 'z', 'yaw', 'pitch', 'half', 'lens'] as const
export const ISO_YAW = 39.5

export class Eye {
  goal: Shot = { x: 0, y: 0, z: 0, yaw: 0, pitch: 0, half: 1, lens: FLAT }
  now: Shot = { ...this.goal }
  aspect = 1
  private radius = 1
  private flat = new OrthographicCamera(-1, 1, 1, -1, 0.1, 100)
  private deep = new PerspectiveCamera(62, 1, 0.1, 100)

  /** The camera to draw with. */
  get camera(): any {
    const s = this.now, flat = s.lens <= FLAT * 1.001, c: any = flat ? this.flat : this.deep, far = flat ? this.radius * 3 : s.half / s.lens
    c.rotation.set(s.pitch, s.yaw, 0, 'YXZ')
    const ahead = new Vector3(0, 0, -1).applyEuler(c.rotation)
    c.position.set(s.x, s.y, s.z).addScaledVector(ahead, -far)
    if (flat) Object.assign(c, { left: -s.half * this.aspect, right: s.half * this.aspect, top: s.half, bottom: -s.half, near: 0.1, far: this.radius * 6 })
    else Object.assign(c, { fov: Math.atan(s.lens) * 2 / RAD, aspect: this.aspect, near: Math.max(0.12, far - this.radius * 2.5), far: far + this.radius * (far < this.radius ? 6 : 2.5) })
    c.updateProjectionMatrix()
    c.updateMatrixWorld()
    return c
  }
  get onFoot() { return this.goal.lens > FLAT }
  get settled() { return KEYS.every(k => this.now[k] === this.goal[k]) }

  place(radius: number) { this.radius = radius }
  /** The shot in which the box from `low` to `high` fills the picture. */
  fit(low: P3, high: P3, yaw: number, pitch: number, room = 1.03): Shot {
    const turn = new Quaternion().setFromEuler(this.flat.rotation.clone().set(pitch * RAD, yaw * RAD, 0, 'YXZ')), side = new Vector3(1, 0, 0).applyQuaternion(turn), up = new Vector3(0, 1, 0).applyQuaternion(turn)
    let [a0, a1, b0, b1] = [Infinity, -Infinity, Infinity, -Infinity]
    for (let i = 0; i < 8; i++) {
      const p = new Vector3(i & 1 ? high[0] : low[0], i & 2 ? high[1] : low[1], i & 4 ? high[2] : low[2]), a = p.dot(side), b = p.dot(up)
      a0 = Math.min(a0, a); a1 = Math.max(a1, a); b0 = Math.min(b0, b); b1 = Math.max(b1, b)
    }
    const c = side.multiplyScalar((a0 + a1) / 2).addScaledVector(up, (b0 + b1) / 2)
    return { x: c.x, y: c.y, z: c.z, yaw: yaw * RAD, pitch: pitch * RAD, half: Math.max((b1 - b0) / 2, (a1 - a0) / 2 / this.aspect) * room, lens: FLAT }
  }
  /** Somebody who stands there and looks. */
  stand(x: number, y: number, z: number, yaw: number, pitch: number): Shot {
    const cos = Math.cos(pitch)
    return { x: x - Math.sin(yaw) * cos, y: y + Math.sin(pitch), z: z - Math.cos(yaw) * cos, yaw, pitch, half: OPEN, lens: OPEN }
  }
  /** Where the eyes are when they are on foot. */
  eyes(s = this.goal) { const cos = Math.cos(s.pitch); return { x: s.x + Math.sin(s.yaw) * cos, y: s.y - Math.sin(s.pitch), z: s.z + Math.cos(s.yaw) * cos } }

  go(shot: Shot, at_once: boolean) {
    this.goal = shot
    const around = Math.round((this.now.yaw - shot.yaw) / (2 * Math.PI)) * 2 * Math.PI                       // by the short side
    this.now.yaw -= around
    if (at_once) this.now = { ...shot }
  }
  /** Nearer to where it goes. True while it moves. */
  step(seconds: number, slow: number): boolean {
    if (this.settled) return false
    const part = 1 - Math.exp(-seconds / slow), a = this.now, b = this.goal
    for (const k of ['x', 'y', 'z', 'yaw', 'pitch'] as const) a[k] += (b[k] - a[k]) * part
    for (const k of ['half', 'lens'] as const) a[k] *= (b[k] / a[k]) ** part
    if (Math.abs(a.x - b.x) + Math.abs(a.y - b.y) + Math.abs(a.z - b.z) < b.half * 0.003 && Math.abs(a.yaw - b.yaw) + Math.abs(a.pitch - b.pitch) < 0.002 && Math.abs(Math.log(a.lens / b.lens)) + Math.abs(Math.log(a.half / b.half)) < 0.01) this.now = { ...b }
    return true
  }
  /** One point of the screen, in units of the place, when it is flat. */
  unit(height: number) { return this.goal.half * 2 / height }
  /** The directions of the screen in the place. */
  sides() { const c = this.camera.matrixWorld.elements; return { side: [c[0], c[1], c[2]] as P3, up: [c[4], c[5], c[6]] as P3 } }
}
