// The books of a place: four instanced meshes (cover, pages, label and bands), whatever their number. A book that is chosen comes out of its shelf.
import { BoxGeometry, Color, Group, InstancedMesh, Matrix4, MeshLambertMaterial, PlaneGeometry } from '../../vendor/three.module.js'
import { BOOKS, C } from './bodies.js'
import type { Volume } from './kit.js'

const DEEP = 0.62, COVERS = [...BOOKS].map(c => new Color(c)), CLOTH = new MeshLambertMaterial({ color: 0xffffff }), PAPER = new MeshLambertMaterial({ color: C.paper })

export class Volumes {
  group = new Group()
  private list: Volume[]
  private meshes: any[]
  private out: number[]
  private goal: number[]
  private lit: number[]

  constructor(list: Volume[]) {
    this.list = list
    this.out = list.map(() => 0)
    this.goal = list.map(() => 0)
    this.lit = list.map(() => 1)
    const top = new PlaneGeometry(1, 1).rotateX(-Math.PI / 2), face = new PlaneGeometry(1, 1)
    this.meshes = [new InstancedMesh(new BoxGeometry(1, 1, 1), CLOTH, list.length), new InstancedMesh(top, PAPER, list.length), new InstancedMesh(face, PAPER, list.length), new InstancedMesh(face, CLOTH, list.length * 2)]
    this.meshes[0].castShadow = true
    for (const m of this.meshes) { m.receiveShadow = true; m.frustumCulled = false; if (list.length) this.group.add(m) }
    list.forEach((_, i) => this.place(i))
  }

  private place(i: number) {
    const v = this.list[i], out = this.out[i], base = v.matrix.clone().multiply(new Matrix4().makeRotationX(out * 0.16).setPosition(0, 0, out)), { width: w, height: h } = v
    const put = (mesh: number, at: number, sx: number, sy: number, sz: number, x: number, y: number, z: number) => this.meshes[mesh].setMatrixAt(at, base.clone().multiply(new Matrix4().makeScale(sx, sy, sz).setPosition(x, y, z)))
    const color = COVERS[v.slot].clone().multiplyScalar(v.shade * this.lit[i]), dark = color.clone().multiplyScalar(0.5)
    put(0, i, w, h, DEEP, 0, h / 2, 0)
    put(1, i, w * 0.72, 1, DEEP * 0.86, 0, h + 0.004, -0.02)
    put(2, i, w * 0.7, h * 0.36, 1, 0, h * 0.6, DEEP / 2 + 0.006)
    put(3, i * 2, w, 0.05, 1, 0, h * 0.13, DEEP / 2 + 0.006)
    put(3, i * 2 + 1, w, v.band ? 0.05 : 0.0001, 1, 0, h * (v.band === 1 ? 0.88 : 0.22), DEEP / 2 + 0.006)
    this.meshes[0].setColorAt(i, color); this.meshes[3].setColorAt(i * 2, dark); this.meshes[3].setColorAt(i * 2 + 1, dark)
    for (const m of this.meshes) { m.instanceMatrix.needsUpdate = true; if (m.instanceColor) m.instanceColor.needsUpdate = true }
  }

  /** `how` says how far out each one goes: a book, or all the ones of a collection a little. */
  aim(how: (v: Volume) => number) { this.list.forEach((v, i) => { this.goal[i] = how(v) }) }
  /** Whether the last step moved something, also when with it everything got to its place: the shadows have to know. */
  touched = false
  /** True while something is moving. */
  step(part: number): boolean {
    let moving = this.touched = false
    for (let i = 0; i < this.list.length; i++) {
      if (this.out[i] === this.goal[i]) continue
      this.touched = true
      this.out[i] += (this.goal[i] - this.out[i]) * part
      if (Math.abs(this.goal[i] - this.out[i]) < 0.004) this.out[i] = this.goal[i]; else moving = true
      this.lit[i] = 1 + 0.5 * Math.min(1, this.out[i] / 0.5)
      this.place(i)
    }
    return moving
  }
  dispose() { for (const m of this.meshes) { m.geometry.dispose(); m.dispose() } }
}
