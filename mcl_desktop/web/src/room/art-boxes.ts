// Many boxes in one mesh: each box keeps its own colour in its corners, so that a whole character is one draw. Owner: art.
import { BoxGeometry, BufferGeometry, Color, Euler, Float32BufferAttribute, Matrix4, Mesh, MeshLambertMaterial, Quaternion, Vector3 } from '../../vendor/three.module.js'

/** Width, height, depth; where it stands (y is its lowest side); colour; and how it is turned on y, x and z around its own centre. */
export type Box = [w: number, h: number, d: number, x: number, y: number, z: number, color: number, turnY?: number, turnX?: number, turnZ?: number]

const made = new Map<string, BufferGeometry>()                  // the same drawing is built once, and can be disposed and used again
/** One material for everything that is made here: the colour is in the geometry. */
export const COAT = new MeshLambertMaterial({ vertexColors: true })
const UNIT = new BoxGeometry(1, 1, 1)

export function carve(boxes: Box[]): BufferGeometry {
  const at = UNIT.getAttribute('position'), up = UNIT.getAttribute('normal'), order = UNIT.getIndex(), each = at.count
  const places = new Float32Array(boxes.length * each * 3), normals = new Float32Array(places.length), colors = new Float32Array(places.length), index: number[] = []
  const m = new Matrix4(), q = new Quaternion(), v = new Vector3(), c = new Color()
  boxes.forEach(([w, h, d, x, y, z, color, ty = 0, tx = 0, tz = 0], n) => {
    q.setFromEuler(new Euler(tx, ty, tz, 'YXZ'))
    m.compose(new Vector3(x, y + h / 2, z), q, new Vector3(w, h, d))
    c.setHex(color)
    for (let k = 0; k < each; k++) {
      const o = (n * each + k) * 3
      v.fromBufferAttribute(at, k).applyMatrix4(m).toArray(places, o)
      v.fromBufferAttribute(up, k).applyQuaternion(q).toArray(normals, o)
      const low = up.getY(k) < -0.5 ? 0.8 : 1                   // the side that looks down is a little darker, as if it were painted
      colors[o] = c.r * low; colors[o + 1] = c.g * low; colors[o + 2] = c.b * low
    }
    for (let k = 0; k < order.count; k++) index.push(n * each + order.getX(k))
  })
  const g = new BufferGeometry()
  g.setAttribute('position', new Float32BufferAttribute(places, 3))
  g.setAttribute('normal', new Float32BufferAttribute(normals, 3))
  g.setAttribute('color', new Float32BufferAttribute(colors, 3))
  g.setIndex(index)
  return g
}

/** The mesh of these boxes. Two calls with the same key share the geometry, and the boxes of the second one are not read. */
export function solid(key: string, boxes: Box[] | (() => Box[])): Mesh {
  let g = made.get(key)
  if (!g) made.set(key, g = carve(typeof boxes === 'function' ? boxes() : boxes))
  const mesh = new Mesh(g, COAT)
  mesh.castShadow = mesh.receiveShadow = true
  return mesh
}
