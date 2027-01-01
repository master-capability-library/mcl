// The open air: paving, water, hedges, benches and the stalls of books.
import { CircleGeometry, CylinderGeometry } from '../../vendor/three.module.js'
import { ball, BOOKS, C, drum } from './bodies.js'
import type { Kit } from './kit.js'

// --- outside -----------------------------------------------------------------------------------------------------------------------
export function path(k: Kit, { w, d, y = 0.05, tint = 0xffffff }: { w: number; d: number; y?: number; tint?: number }) {
  k.quad('path', tint, [-w / 2, y, d / 2], [w / 2, y, d / 2], [w / 2, y, -d / 2], [-w / 2, y, -d / 2])
}
/** The square: rings of paving around the fountain. */
export function plaza(k: Kit, { r = 10 }: { r?: number }) {
  k.body('path', C.ivory, new CylinderGeometry(r, r, 0.1, 40), 0, 0.05, 0); k.body('path', 0xc6c5bd, new CylinderGeometry(r - 0.7, r - 0.7, 0.1, 40), 0, 0.09, 0);
  k.body('path', C.ivory, new CylinderGeometry(r * 0.52, r * 0.52, 0.1, 32), 0, 0.13, 0)
  drum(k, 'stone', C.lime, 3.5, 3.6, 0.8, 0, 0.1, 0, 20); drum(k, 'matte', C.ivory, 3.7, 3.7, 0.14, 0, 0.86, 0, 20);
  k.body('water', 0xffffff, new CircleGeometry(3.2, 20), 0, 1.03, 0, [-Math.PI / 2, 0, 0])
  drum(k, 'matte', C.lime, 0.4, 0.7, 1.7, 0, 0.9, 0, 10); drum(k, 'matte', C.ivory, 1.5, 0.6, 0.36, 0, 2.5, 0, 14);
  k.body('water', 0xffffff, new CircleGeometry(1.36, 14), 0, 2.88, 0, [-Math.PI / 2, 0, 0]); drum(k, 'matte', C.ivory, 0.22, 0.34, 0.9, 0, 2.8, 0, 8);
  ball(k, 'matte', C.brass, 0.3, 0, 3.9, 0)
  k.solid(6.6, 3, 6.6)
}
export function pond(k: Kit, { w, d }: { w: number; d: number }) {
  for (const [x, z, long, deep] of [[0, -d / 2, w + 0.8, 0.8], [0, d / 2, w + 0.8, 0.8], [-w / 2, 0, 0.8, d - 0.8], [w / 2, 0, 0.8, d - 0.8]]) k.box('matte', C.lime, long, 0.42, deep, x, 0, z)
  k.quad('water', 0xffffff, [-w / 2, 0.2, d / 2], [w / 2, 0.2, d / 2], [w / 2, 0.2, -d / 2], [-w / 2, 0.2, -d / 2])
  for (const [x, z, s] of [[-0.3, 0.2, 0.9], [-0.24, 0.3, 0.6], [0.32, -0.22, 0.8], [0.2, 0.3, 0.55]]) k.body('matte', C.moss, new CylinderGeometry(s, s, 0.05, 7), x * w, 0.24, z * d)
  k.solid(w + 0.8, 1, d + 0.8)
}
/** Hedges are cut grass on their side: they follow the season with it. */
export function hedge(k: Kit, { w, d, h = 0.95 }: { w: number; d: number; h?: number }) { k.box('grass', 0xb4c9ab, w, h, d, 0, 0, 0); k.solid(w, h, d) }
export function garden(k: Kit, { w, d }: { w: number; d: number }) {
  for (const z of [-d / 2, d / 2]) k.at(0, 0, z, 0, () => hedge(k, { w, d: 0.8 }))
  for (const x of [-w / 2 + 0.4, w / 2 - 0.4]) k.at(x, 0, 0, 0, () => hedge(k, { w: 0.8, d: d - 0.8 }))
}
export function bench(k: Kit, {}: {}) {
  for (const e of [-1, 1]) k.box('matte', C.graphite, 0.14, 0.62, 0.7, e * 0.95, 0, 0); for (const z of [-0.22, 0, 0.22]) k.box('wood', C.wood, 2.3, 0.08, 0.18, 0, 0.62, z);
  for (const y of [0.9, 1.15]) k.box('wood', C.wood, 2.3, 0.18, 0.07, 0, y, -0.36); k.solid(2.3, 1, 0.9)
}

/** A stall in the open air for one collection, with its awning in stripes. */
export function stall(k: Kit, { of }: { of: number }) {
  const slot = k.groups[of]
  if (slot === undefined) return
  for (const x of [-2.6, 2.6]) for (const [z, h] of [[-1.3, 4.3], [1.5, 3.5]]) k.box('wood', C.wood, 0.2, h, 0.2, x, 0, z)
  k.box('wood', C.wood, 5.4, 1.15, 1.6, 0, 0, 0.5); k.box('matte', C.ivory, 5.7, 0.12, 1.9, 0, 1.15, 0.5); k.box('wood', C.dark, 5.2, 1.5, 0.12, 0, 1.3, -1.2)
  for (let i = 0; i < 9; i++) {
    const x = -3.15 + i * 0.7, color = i % 2 ? C.paper : BOOKS[slot]
    k.quad('matte', color, [x, 3.4, 2.4], [x + 0.7, 3.4, 2.4], [x + 0.7, 4.7, -1.6], [x, 4.7, -1.6]);
    k.quad('matte', color, [x + 0.7, 3.36, 2.4], [x, 3.36, 2.4], [x, 4.66, -1.6], [x + 0.7, 4.66, -1.6]);
    k.quad('matte', color, [x, 2.95, 2.42], [x + 0.7, 2.95, 2.42], [x + 0.7, 3.4, 2.42], [x, 3.4, 2.42])
  }
  for (const [row, z, y] of [[0, 0.85, 1.27], [1, 0.1, 1.27]]) {
    if (row) k.box('wood', C.dark, 5, 0.4, 0.7, 0, y, z);
    for (let x = -2.4; x < 2.3;) {
      const wide = 0.26 + k.chance() * 0.14; k.volume(wide, 0.66 + k.chance() * 0.22, slot, x + wide / 2, y + (row ? 0.4 : 0), z, { band: Math.floor(k.chance() * 3) });
      x += wide + (k.chance() < 0.12 ? 0.5 : 0.02)
    }
  }
  crateOpen(k, 3.5, 0.9); crateOpen(k, -3.6, 0.2)
  k.solid(6.2, 3, 3.2, 0, 0, 0.2); k.pick('group', slot, 6.4, 4.8, 4.2, 0, 0, 0.4); k.mark('group', slot, 0, 5, -2)
}
function crateOpen(k: Kit, x: number, z: number) { k.box('wood', C.wood, 1, 0.5, 0.8, x, 0, z); k.box('matte', C.paper, 0.8, 0.1, 0.6, x, 0.48, z) }

/** The ground of the campus, with its edge: a model on a table. Whoever walks sees that it goes on. */
export function ground(k: Kit, { w, d }: { w: number; d: number }) {
  k.box('matte', 0x6b5a4e, w, 1.6, d, 0, -1.63, 0); k.box('matte', C.dark, w + 1.6, 0.5, d + 1.6, 0, -2.1, 0)
  k.quad('grass', 0xffffff, [-w / 2, 0, d / 2], [w / 2, 0, d / 2], [w / 2, 0, -d / 2], [-w / 2, 0, -d / 2]); k.floor(w - 5, d - 5)
  k.inside(() => { for (const [x, z, long, deep] of [[0, -d / 2 - 90, w + 360, 180], [0, d / 2 + 90, w + 360, 180], [-w / 2 - 90, 0, 180, d], [w / 2 + 90, 0, 180, d]]) k.quad('grass', 0xe4ece0, [x - long / 2, -0.02, z + deep / 2], [x + long / 2, -0.02, z + deep / 2], [x + long / 2, -0.02, z - deep / 2], [x - long / 2, -0.02, z - deep / 2]) })
}
