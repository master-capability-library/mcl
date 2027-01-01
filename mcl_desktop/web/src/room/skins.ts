// The materials of the places: one for each skin, the same ones in the four scales. Those that show the season, the weather or the hour are painted again when these change.
import { Color, LinearMipmapLinearFilter, MeshBasicMaterial, MeshLambertMaterial, RepeatWrapping } from '../../vendor/three.module.js'
import { lampsAt, type Air } from './ambient.js'
import type { Skin } from './kit.js'
import { brick, glass, grass, outlook, paint, path, planks, rgb, roof, rug, stone, tiles, water } from './pixels.js'

/** The round window of the great hall: rings of coloured glass in lead, painted point by point. */
const rose = () => paint(48, 48, (x, y) => {
  const u = x - 23.5, v = y - 23.5, r = Math.hypot(u, v), a = Math.atan2(v, u) / Math.PI * 180 + 360, ring = r < 5 ? 0 : r < 13 ? 1 : r < 20 ? 2 : 3
  if (r > 23) return rgb(0x3b474d)
  const petals = [1, 8, 16, 24][ring], turn = a / 360 * petals, near = Math.abs(turn - Math.round(turn)) * 360 / petals * Math.PI / 180 * r
  if (Math.abs(r - 5) < 0.7 || Math.abs(r - 13) < 0.7 || Math.abs(r - 20) < 0.7 || ring && near < 0.6) return rgb(0x2a343a)
  return rgb([[0xf3dfa8], [0x7db7d6, 0xb6a0cc], [0xa9c6a0, 0x5d93b5, 0xe4c98f, 0x8d73ad], [0x4f86a8, 0x86ab7e]][ring][Math.floor(turn) % [1, 2, 4, 2][ring]])
})

const FIXED: Partial<Record<Skin, () => any>> = { wood: () => planks(0xdedede, [1, 1]), stone: () => stone(0xe2e2e2, [1, 1]), brick: () => brick(0xdadada, 0xf4f4f4, [1, 1]), tiles: () => tiles(0xd6dcd4, 0xe8ebe0, 0xb4beb8, 0x9db79f),
  rose, rug: () => rug(0x5d4f78, 0xa9b8a2, 0xd8c9a4) }
const CHANGE: Partial<Record<Skin, (air: Air) => any>> = { grass: air => grass(air, [1, 1]), path: air => path(air, 0xcfc7b6, [1, 1]), roof: air => roof(air, 0x64808f, [1, 1]), water: air => water(air, [1, 1]),
  glass: air => glass(air, [1, 1]), outlook: air => outlook(air) }
const SHINES: Skin[] = ['glass', 'rose', 'outlook', 'glow']      // not lit by the sun: a window or a lamp has its own light

export class Skins {
  private made = new Map<Skin, any>()
  private air: Air | null = null

  of(skin: Skin): any {
    let m = this.made.get(skin)
    if (m) return m
    m = SHINES.includes(skin) ? new MeshBasicMaterial({ vertexColors: true }) : new MeshLambertMaterial({ vertexColors: true })
    this.made.set(skin, m)
    if (FIXED[skin]) m.map = this.even(FIXED[skin]!())
    if (this.air) this.wear(skin, m, this.air)
    return m
  }

  dress(air: Air) { this.air = air; for (const [skin, m] of this.made) this.wear(skin, m, air) }

  private wear(skin: Skin, m: any, air: Air) {
    const lit = lampsAt(air)
    if (CHANGE[skin]) { m.map?.dispose(); m.map = this.even(CHANGE[skin]!(air)) }
    if (skin === 'glow') m.color = new Color(0xffffff).multiplyScalar(0.72 + 0.38 * lit)
    if (skin === 'rose') m.color = new Color(0xffffff).multiplyScalar(1 - 0.4 * lit)
  }
  /** Points of paint near, and their mean from afar: without it, a floor seen from high above glitters when the camera moves. */
  private even(t: any) {
    t.wrapS = t.wrapT = RepeatWrapping
    t.repeat.set(1, 1)
    t.generateMipmaps = true
    t.minFilter = LinearMipmapLinearFilter
    t.anisotropy = 4
    t.needsUpdate = true
    return t
  }
}
