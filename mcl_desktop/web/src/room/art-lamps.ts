// The lamp post of the garden. Its light is painted, not calculated: a point light for each one would cost more than the whole garden. Owner: art.
import { AdditiveBlending, BufferGeometry, Color, Float32BufferAttribute, Group, Mesh, MeshBasicMaterial, PlaneGeometry, Sprite, SpriteMaterial } from '../../vendor/three.module.js'
import { solid } from './art-boxes.js'
import { glow } from './pixels.js'

/** light(0..1) turns on all the lamp posts at once: they share the glass, the halo in the air and the pool of light on the ground. */
export interface Lantern { group: Group; light(amount: number): void }
const FLOOR = new PlaneGeometry(5, 5), OFF = new Color(0x8fa9b2), ON = new Color(0xffe0a3)
const added = { transparent: true, opacity: 0, blending: AdditiveBlending, depthWrite: false, fog: false }
type Look = { glass: MeshBasicMaterial; pool: MeshBasicMaterial; halo: SpriteMaterial; glint: MeshBasicMaterial }
let shared: Look | null = null
function look(): Look {
  if (shared) return shared
  const map = glow()
  return shared = { glass: new MeshBasicMaterial({ color: OFF }), pool: new MeshBasicMaterial({ ...added, map }), halo: new SpriteMaterial({ ...added, map }), glint: new MeshBasicMaterial({ ...added, vertexColors: true }) }
}

// What a lamp leaves on the water that it stands beside: broken lines in the direction of the water's own, that go away from the post and get weaker.
// Each one: how far along x and z from the post, its length and how strong. They do not move.
const LINES = [[3.2, 3.9, 1.5, 0.9], [4.1, 4.4, 0.8, 0.8], [3.6, 4.9, 1.7, 1], [4.6, 5.4, 1.1, 0.85], [4.2, 5.9, 0.6, 0.7], [5.2, 6.4, 1.4, 0.7], [4.9, 7.4, 0.8, 0.5], [6, 7.9, 1.1, 0.42], [5.8, 8.9, 0.5, 0.3], [6.8, 9.4, 0.8, 0.2]]
export function glint(): Group {
  const at: number[] = [], paint: number[] = [], thick = 0.2, { r, g, b: blue } = new Color(0xffb866)
  for (const [x, z, long, much] of LINES) {
    const [a, b, c, d] = [x - long / 2, x + long / 2, z - thick / 2, z + thick / 2]
    at.push(a, 0, d, b, 0, d, b, 0, c, a, 0, d, b, 0, c, a, 0, c)
    for (let i = 0; i < 6; i++) paint.push(r * much, g * much, blue * much)
  }
  const shape = new BufferGeometry().setAttribute('position', new Float32BufferAttribute(at, 3)).setAttribute('color', new Float32BufferAttribute(paint, 3)), mesh = new Mesh(shape, look().glint), group = new Group()
  mesh.position.y = 0.25                                         // over the water of the pond and under its leaves
  group.add(mesh)
  return group
}


export function lantern(): Lantern {
  const group = new Group(), post = solid('lantern', [
    [0.44, 0.14, 0.44, 0, 0, 0, 0x4d4a58], [0.3, 0.1, 0.3, 0, 0.14, 0, 0x5b5866], [0.1, 1.5, 0.1, 0, 0.24, 0, 0x5b5866], [0.2, 0.07, 0.2, 0, 1.05, 0, 0x6f6c79], [0.34, 0.07, 0.34, 0, 1.72, 0, 0x4d4a58],
    [0.05, 0.42, 0.05, -0.14, 1.79, -0.14, 0x4d4a58], [0.05, 0.42, 0.05, 0.14, 1.79, -0.14, 0x4d4a58], [0.05, 0.42, 0.05, -0.14, 1.79, 0.14, 0x4d4a58], [0.05, 0.42, 0.05, 0.14, 1.79, 0.14, 0x4d4a58],
    [0.46, 0.08, 0.46, 0, 2.2, 0, 0x4d4a58], [0.28, 0.1, 0.28, 0, 2.28, 0, 0x5b5866], [0.08, 0.1, 0.08, 0, 2.38, 0, 0x6f6c79]]), pane = solid('lantern-pane', [[0.24, 0.38, 0.24, 0, 1.8, 0, 0xffffff]])
  const kept = look()
  pane.material = kept.glass
  pane.castShadow = pane.receiveShadow = false
  const pool = new Mesh(FLOOR, kept.pool), halo = new Sprite(kept.halo)
  pool.rotation.x = -Math.PI / 2
  pool.position.y = 0.06
  halo.position.y = 1.98
  halo.scale.setScalar(2)
  group.add(post, pane, pool, halo)
  return {
    group,
    light(amount) {
      kept.glass.color.copy(OFF).lerp(ON, amount)
      kept.pool.opacity = amount * 0.55
      kept.halo.opacity = amount * 0.65
      kept.glint.opacity = Math.max(0, amount - 0.5) * 1.3       // only when it is dark: by day the water shows the sky
      pool.visible = halo.visible = amount > 0.02
    },
  }
}
