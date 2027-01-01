// The list of pieces that places.ts puts together. No place has geometry of its own: it is made of these.
import type { Kind } from './figures.js'
import * as furniture from './furniture.js'
import * as grounds from './grounds.js'
import type { Kit, Plant } from './kit.js'
import * as masonry from './masonry.js'

/** Somebody who stands there: decoration, always. */
function person(k: Kit, { kind, size, seed, lean = 0 }: { kind: Kind; size?: number; seed?: number; lean?: number }) { k.person(kind, 0, 0, 0, lean, size, seed) }
/** Trees, bushes, lamp posts and their light on the water, each in its spot. */
function growth(k: Kit, { kind, size = 2.2, spots }: { kind: Plant; size?: number; spots: [number, number][] }) {
  for (const [x, z] of spots) { k.plant(kind, x, z, size); if (kind !== 'bush' && kind !== 'glint') k.solid(0.7, 3, 0.7, x, 0, z) }
}

const PARTS = { ...masonry, ...furniture, ...grounds, person, growth }
export type Step = { [K in keyof typeof PARTS]: [K, [number, number, number], number, Parameters<(typeof PARTS)[K]>[1]?] }[keyof typeof PARTS]
/** Each step is a piece, where it stands, how many quarters of a turn, and how it is. */
export function put(k: Kit, plan: Step[]) {
  for (const [name, [x, y, z], quarters, how] of plan) k.at(x, y, z, quarters * Math.PI / 2, () => (PARTS[name] as (k: Kit, how: any) => void)(k, how ?? {}))
}
