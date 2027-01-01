// The palette of the places and the round bodies that several pieces use.
import { CylinderGeometry, SphereGeometry, TorusGeometry } from '../../vendor/three.module.js'
import type { Kit, Skin } from './kit.js'

/** Mineral blue, sage, plum, graphite and ivory; amber is only for lamps. BOOKS are the colours of the collections: nothing else has them. */
export const C = { wall: 0x5b8397, wall2: 0x6b93a4, ivory: 0xece5d3, lime: 0xd3ccbb, wood: 0x9a8290, dark: 0x4d3f50, graphite: 0x36454d, sage: 0x87a585, moss: 0x5f8262, plum: 0x74608c, brass: 0xc2a36d, clay: 0xb98a78, slate: 0x64808f, seat: 0x6b8794, paper: 0xefe8d6, amber: 0xf2c47e }
export const BOOKS = [0x3a98ce, 0x7baa45, 0xa55d96, 0x8c9aa0]

export const drum = (k: Kit, skin: Skin, color: any, top: number, bottom: number, h: number, x: number, y: number, z: number, sides = 10) => k.body(skin, color, new CylinderGeometry(top, bottom, h, sides), x, y + h / 2, z)
export const ball = (k: Kit, skin: Skin, color: any, r: number, x: number, y: number, z: number) => k.body(skin, color, new SphereGeometry(r, 12, 9), x, y, z)
export const ring = (k: Kit, color: any, r: number, thick: number, x: number, y: number, z: number, lean: [number, number, number]) => k.body('matte', color, new TorusGeometry(r, thick, 5, 28), x, y, z, lean)
