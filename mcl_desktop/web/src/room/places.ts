// The four places, as lists of pieces: [piece, [x, y, z], quarters of a turn, how it is]. To change a place is to change its list.
import { C } from './bodies.js'
import type { Kit } from './kit.js'
import { GREAT, HOUSE, LIBRARY, PLAZA, POND, SITE } from './layout.js'
import type { Hole } from './masonry.js'
import type { Scale } from './messages.js'
import { put, type Step } from './parts.js'

/** A place where a walk stops: where the eyes are over the floor and where they look (degrees; 0 is the back wall, 90 the left one). */
export interface Stop { x: number; y: number; z: number; yaw: number; pitch: number }
/** How a visitor goes, as points of the floor: from the door (`enter`) to the first free spot with the librarian (`desk`: as many as fit without meeting), and from there to the shelves of each collection (`front`; in the house, of each bay,
    and there each book has its own place in front of it). `search` is where the librarian looks for something. `sign`: how big the mark over the visitor is, in the places where they would be lost. */
export interface Way { enter: [number, number][]; desk: [number, number][]; front: ([number, number][] | null)[]; search: number; size: number; speed: number; sign: number }
export interface Place { visit: Way; plan: Step[]; radius: number; outside: boolean; pitch: number; low: [number, number, number]; high: [number, number, number]; stops: Stop[]; eye: number; pace: number; power: number }

const row = (n: number, gap: number, how: Omit<Hole, 'x'>, middle = 0): Hole[] => Array.from({ length: n }, (_, i) => ({ ...how, x: middle + (i - (n - 1) / 2) * gap }))
const along = (n: number, x0: number, z0: number, x1: number, z1: number): [number, number][] => Array.from({ length: n }, (_, i) => [x0 + (x1 - x0) * i / Math.max(1, n - 1), z0 + (z1 - z0) * i / Math.max(1, n - 1)])
const around = (n: number, x: number, z: number, r: number, from = 0): [number, number][] => Array.from({ length: n }, (_, i) => [x + r * Math.cos(from + i / n * 6.2832), z + r * Math.sin(from + i / n * 6.2832)])

// --- the house: one room, and the only one where each book is a record ---------------------------------------------------------
const house: Place = {
  visit: { enter: [[-3, 4.4], [-1.6, 3.95], [3.3, 3.95], [3.4, 1.6]], desk: [[4.75, 0.75], [5.6, 2.05]], front: [-3.9, -0.4, 3.1, 3.1].map(x => [[3.4, -0.9], [x, -2.4]]), search: -2.08, size: 1.45, speed: 3.4, sign: 0 },
  radius: 9, outside: false, pitch: 27, low: [-7.4, -0.55, -5.1], high: [7, 6.3, 4.75], eye: 2.5, pace: 0.5, power: 1,
  stops: [{ x: 4.7, y: 0, z: 3.6, yaw: 42, pitch: -8 }, { x: 0.2, y: 0, z: -1.2, yaw: 0, pitch: -2 }, { x: -2.6, y: 0, z: 3.7, yaw: 75, pitch: -5 }],
  plan: [
    ['room', [0, 0, 0], 0, { w: 14, d: 9.5, h: 6.2, tint: 0xdfe6e2, left: [{ x: -0.6, w: 4.1, sill: 1.35, head: 5, pane: 'outlook', bars: [4, 2] }],
      front: [{ x: -3, w: 2, sill: 0, head: 4.4, pane: 'door' }, { x: 2.6, w: 3, sill: 1.5, head: 4.8, pane: 'outlook', bars: [3, 2] }], right: [{ x: 0.6, w: 3.4, sill: 1.5, head: 4.8, pane: 'outlook', bars: [3, 2] }] }],
    ['shelf', [-0.4, 0, -4.7], 0, { bays: 3, rows: 4, own: true }], ['ladder', [5.75, 0, -3.5], 0],
    ['carpet', [0.7, 0, 1.75], 0, {}], ['table', [0.7, 0, 1.75], 0, { w: 3.7, d: 1.7, chairs: 2 }],
    ['clock', [-7, 4.35, 3.65], 1, { r: 0.55 }], ['armchair', [-5.3, 0, 2.2], 1, { color: C.plum }], ['lampOn', [-5.7, 0, 3.8], 0, { stand: 2.6, power: 2.5 }], ['plant', [-6.2, 0, -1.9], 0, { s: 0.95 }],
    ['person', [5.7, 0, -0.7], 0, { kind: 'librarian', lean: -0.6 }], ['person', [-2.7, 0, 2.5], 0, { kind: 'reader', lean: 0.9 }],
    ['person', [4.7, 0.05, 2.7], 0, { kind: 'cat', size: 1.1, lean: 0.4 }],
  ],
}

// --- the library: a bookcase for each collection, tall windows and two long tables ------------------------------------------------
const library: Place = {
  visit: { enter: [[0, 9.2], [0, 8.7]], desk: [[3.6, 8.8], [-1.3, 8.1], [-1.3, 6.8]], front: [-11.1, -5.3, 3.7, 9.9].map(x => [[0, 8.6], [0, -5.5], [x, -5.5], [x, -7.2]]), search: Math.PI, size: 1.45, speed: 5.4, sign: 0.2 },
  radius: 17, outside: false, pitch: 30, low: [-15.4, -0.55, -9.9], high: [15, 9.2, 9.5], eye: 2.5, pace: 0.7, power: 1.6,
  stops: [{ x: -1.4, y: 0, z: 8.3, yaw: -6, pitch: 0 }, { x: 0, y: 0, z: -4.6, yaw: 25, pitch: 2 }, { x: -12.4, y: 0, z: -4.5, yaw: 245, pitch: -4 }],
  plan: [
    ['room', [0, 0, 0], 0, { w: 30, d: 19, h: 9, tint: 0xd9e0dc, left: row(3, 5.4, { w: 3.6, sill: 1.1, head: 7.8, arch: true, pane: 'outlook', bars: [3, 5] }),
      front: [{ x: 0, w: 3.2, sill: 0, head: 5, pane: 'door' }, ...row(2, 18, { w: 3.6, sill: 1.1, head: 7.8, arch: true, pane: 'outlook', bars: [3, 5] })], right: row(2, 8, { w: 3.6, sill: 1.1, head: 7.8, arch: true, pane: 'outlook', bars: [3, 5] }) }],
    ...[0, 1, 2, 3].map((of, i): Step => ['shelf', [-11.1 + i * 7.4, 0, -9.45], 0, { bays: 2, rows: 5, of }]),
    ...[0, 1, 2, 3, 4].map((i): Step => ['post', [-14.8 + i * 7.4, 0, -9.5], 0, { w: 0.34, h: 8.4 }]),
    ['ladder', [-3.8, 0, -7.6], 0, { h: 6.2 }], ['ladder', [11.6, 0, -7.6], 0, { h: 6.2 }],
    ['carpet', [-6.2, 0, -0.2], 0, { w: 10.6, d: 4, plain: C.plum }], ['carpet', [-6.2, 0, 4.4], 0, { w: 10.6, d: 4, plain: 0x4f6f80 }],
    ['table', [-6.2, 0.05, -0.2], 0, { w: 8.6, d: 1.9, lamps: 2, chairs: 4, power: 34 }], ['table', [-6.2, 0.05, 4.4], 0, { w: 8.6, d: 1.9, lamps: 2, chairs: 4, power: 0 }],
    ['stack', [9.2, 0, -3.1], 0, { bays: 2, of: 0 }], ['stack', [9.2, 0, 0.6], 0, { bays: 2, of: 1 }], ['stack', [9.2, 0, 4.3], 0, { bays: 2, of: 2 }],
    ['counter', [3.4, 0, 7.4], 0, { w: 5.4 }], ['drawers', [10.6, 0, 6.2], 0, { n: 6 }], ['globe', [2.7, 0, -4.2], 0, { stand: true, r: 0.85 }],
    ['armchair', [-13, 0, 3], 1, { color: C.plum }], ['armchair', [-13, 0, 0.4], 1, { color: C.sage }], ['plant', [-13.7, 0, -5.3], 0, { s: 1.3 }],
    ['plant', [-13.7, 0, 8.4], 0, { s: 1.1 }], ['plant', [13.8, 0, 3], 0, { s: 1.2 }],
    ['crown', [-6.2, 6.4, 2], 0, { from: 2.6 }], ['crown', [7, 6.4, 0], 0, { from: 2.6 }],
    ['person', [3.9, 0, 6], 0, { kind: 'librarian' }], ['person', [-1.5, 0, -6.6], 0, { kind: 'reader', lean: 2.7, seed: 1 }],
    ['person', [5, 0, 2.5], 0, { kind: 'reader', lean: -0.6, seed: 2 }], ['person', [5.1, 1.42, 7.4], 0, { kind: 'cat', size: 1, lean: 0.5 }],
  ],
}

// --- the great library: a hall of two floors, the flight of stairs and the gallery around it ------------------------------------------
const tall = { w: 4.2, sill: 9, head: 15.4, arch: true, pane: 'outlook', bars: [3, 5] } as const
const great: Place = {
  visit: { enter: [[0, 13.4], [1.4, 12.6]], desk: [[13.6, 12.2], [12.4, 12.2], [14.8, 12.2]], search: Math.PI, size: 1.45, speed: 7.5, sign: 0.34,
    // the stairs are in the middle: each half has its own way; the fourth collection is only in the gallery
    front: [...[-10.2, -4.3].map((x): [number, number][] => [[8.4, 12.6], [-4.2, 12.7], [-4.9, 7.5], [-4.6, 4.4], [-2.75, 2.4], [-2.75, -5.8], [x, -5.8], [x, -7.4]]), [[8.4, 12.6], [8.2, -5.6], [13.4, -5.6], [13.4, -7.4]], null] },
  radius: 27, outside: false, pitch: 31, low: [-23.4, -0.55, -14.4], high: [23, 17.2, 14], eye: 2.6, pace: 1, power: 1.5,
  stops: [{ x: 18.5, y: 0, z: 11.6, yaw: 52, pitch: 2 }, { x: 1.6, y: 0, z: 9.4, yaw: 0, pitch: 7 }, { x: 12, y: 7.4, z: -10.4, yaw: 140, pitch: -16 }, { x: -20.8, y: 7.4, z: 9, yaw: 300, pitch: -14 }],
  plan: [
    ['room', [0, 0, 0], 0, { w: 46, d: 28, h: 17, tint: 0xdde3df, vault: 6, left: row(3, 7.6, tall, -1.5), front: [{ x: 0, w: 5, sill: 0, head: 6.4, arch: true, pane: 'door' }, ...row(4, 10.4, tall)], right: row(3, 7.6, tall) }],
    // the arches that carry the gallery
    ['arcade', [1.6, 0, -8.9], 0, { n: 7, bay: 5.9 }], ['arcade', [-18.9, 0, 2.2], 1, { n: 4, bay: 5.5 }],
    // the gallery and its shelves
    ['wall', [2.05, 7, -8.9], 0, { w: 41.9, h: 0.4, color: C.lime, trim: C.ivory }], ['path', [0, 7.42, -11.3], 0, { w: 46, d: 5.3, y: 0, tint: 0xd8d2d8 }],
    ['path', [-20.9, 7.42, 2.6], 0, { w: 4.1, d: 22.8, y: 0, tint: 0xd8d2d8 }],
    ['floorAt', [0, 7.4, -11.5], 0, { w: 45, d: 4.4 }], ['floorAt', [-20.9, 7.4, 2.4], 0, { w: 3.2, d: 23 }], ['underside', [0, 6.98, -11.4], 0, { w: 46, d: 5.2 }],
    ['underside', [-20.9, 6.98, 2.6], 0, { w: 4.2, d: 22.8 }], ['wall', [-18.9, 7, 2.6], 1, { w: 22.8, h: 0.4, color: C.lime }],
    ['rail', [-10.3, 7.4, -9.15], 0, { w: 17.6 }], ['rail', [13.6, 7.4, -9.15], 0, { w: 18 }], ['rail', [-19.15, 7.4, 2.6], 1, { w: 22.8 }],
    ...[0, 1, 2, 3].map((of, i): Step => ['shelf', [-16.6 + i * 11.2, 7.4, -13.95], 0, { bays: 3, rows: 4, of, hangs: true }]),
    ...[-22.6, -11, 0.2, 11.4, 22.6].map((x): Step => ['post', [x, 7.4, -14], 0, { w: 0.6, h: 8.8 }]),
    ...[-16.6, -5.4, 5.8, 17].map((x): Step => ['rosette', [x, 14.6, -14], 0, { r: 1.25 }]),
    // the shelves of the ground floor, behind the arches: the names of the collections are on the ones above
    ...([[-16.1, 0], [-10.2, 0], [-4.3, 1], [7.5, 1], [13.4, 2], [19.3, 2]] as const).map(([x, of]): Step => ['shelf', [x, 0, -13.95], 0, { bays: 2, unit: 2.7, rows: 4, of }]),
    ['clock', [0.2, 14.4, -13.7], 0, { r: 1.15 }],
    // the stairs, the carpet that leads to them and the rings of brass
    ['stair', [1.6, 0, 2.15], 0, { w: 5.2, n: 18, rise: 0.411, run: 0.62, carpet: C.plum }], ['carpet', [1.6, 0, 8.4], 0, { w: 3.2, d: 10.4, plain: C.plum }],
    ['sphere', [-11, 0, 4.6], 0, { r: 1.9 }],
    ['table', [-9.4, 0, -3.6], 0, { w: 8.4, d: 2, lamps: 2, chairs: 4, power: 30 }], ['table', [-9.4, 0, 11], 0, { w: 8.4, d: 2, lamps: 2, chairs: 4, power: 0 }],
    ['table', [14.4, 0, -3], 0, { w: 9.6, d: 2, lamps: 2, chairs: 4, power: 30 }], ['table', [14.4, 0, 2.4], 0, { w: 9.6, d: 2, lamps: 2, chairs: 4, power: 0 }],
    ['counter', [13, 0, 10], 0, { w: 7 }], ['drawers', [-22.9, 0, -6.2], 1, { n: 7, rows: 6 }], ['globe', [6.8, 0, 5.8], 0, { stand: true, r: 1 }],
    ['globe', [-2.8, 0, 5.8], 0, { stand: true, r: 1 }],
    ['armchair', [-21, 0, 0], 1, { color: C.plum }], ['armchair', [-21, 0, 5.6], 1, { color: C.sage }], ['armchair', [-21, 0, 11], 1, { color: C.seat }],
    ['plant', [-21.6, 0, 2.8], 0, { s: 1.4 }], ['plant', [-21.6, 0, 8.4], 0, { s: 1.4 }], ['plant', [21.6, 0, -6.6], 0, { s: 1.6 }], ['plant', [-21.8, 7.4, 6.4], 0, { s: 1.3 }],
    ['plant', [-21.8, 7.4, -2.6], 0, { s: 1.3 }],
    ['crown', [-9, 12, 3], 0, { r: 3, from: 8 }], ['crown', [13, 12, 3], 0, { r: 3, from: 8 }],
    ['person', [14, 0, 8.5], 0, { kind: 'librarian' }], ['person', [-4.6, 0, 1.6], 0, { kind: 'reader', lean: 0.8, seed: 1 }],
    ['person', [9, 7.4, -10.4], 0, { kind: 'reader', lean: 2.9, seed: 2 }], ['person', [-20.8, 7.4, 0.6], 0, { kind: 'reader', lean: 1.4, seed: 3 }],
    ['person', [5.9, 0, 11.4], 0, { kind: 'cat', size: 1.3, lean: 0.7 }],
  ],
}

// --- the campus: the three buildings with the size that they have inside, around a square ------------------------------------------------
const arched = { w: 3.5, sill: 1.4, head: 10.4, arch: true, pane: 'glass', bars: [0, 0] } as const, wide = { w: 4, sill: 0.9, head: 6.4, pane: 'glass', bars: [0, 0] } as const, small = { w: 2.2, sill: 1.6, head: 4.4, pane: 'glass', bars: [0, 0] } as const
const campus: Place = {
  visit: { enter: [[-16, 31], [-13.6, 25.6], [-11.2, 17], [-12.9, 8], [-12.6, 1.2]], desk: [[-12.6, -1.3], [-13.9, -1.3], [-11.3, -1.3]], front: [2, 11, 20, 42].map(x => [[-12.6, 1.2], [-6.6, 6.4], [-5.2, 14.6], [x, 14.6], [x, 12.9]]), search: Math.PI, size: 1.6, speed: 9, sign: 1.3 },
  radius: 60, outside: true, pitch: 33, low: [-SITE.w / 2, -2.2, -SITE.d / 2], high: [SITE.w / 2, 12, SITE.d / 2], eye: 2.7, pace: 1.6, power: 0,
  stops: [{ x: -16, y: 0, z: 33, yaw: 0, pitch: 5 }, { x: 6, y: 0, z: 15, yaw: 68, pitch: 6 }, { x: 31, y: 0, z: 17, yaw: 0, pitch: 4 }, { x: -24, y: 0, z: 27, yaw: 70, pitch: 1 }],
  plan: [
    ['ground', [0, 0, 0], 0, SITE],
    ['path', [GREAT.x, 0, 18], 0, { w: 8, d: 40 }], ['path', [11, 0, 15.6], 0, { w: 78, d: 6, y: 0.07 }], ['path', [-29, 0, 21], 0, { w: 24, d: 3.4, y: 0.04 }],
    ['path', [LIBRARY.x, 0, 3], 0, { w: 6, d: 22 }], ['path', [HOUSE.x, 0, 23.5], 0, { w: 3, d: 6, y: 0.04 }],
    ['plaza', [PLAZA.x, 0, PLAZA.z], 0, { r: PLAZA.r }],
    ['block', [GREAT.x, 0, GREAT.z], 0, { w: GREAT.w, d: GREAT.d, h: 13, rise: 7, light: 0.7, door: 2, front: [...row(3, 5.6, arched, -14.2), { x: 0, w: 4.6, sill: 0, head: 10.4, arch: true, pane: 'glass', bars: [0, 0] }, ...row(3, 5.6, arched, 14.2)], side: row(4, 6, arched), back: row(6, 6.4, arched) }],
    ['portico', [GREAT.x, 0, GREAT.z + GREAT.d / 2 + 0.4], 0, { w: 15, n: 4, h: 10.4, d: 3.6, rise: 3.4 }],
    ...[-22, -17, -11.4, 11.4, 17, 22].map((x): Step => ['post', [GREAT.x + x, 0.9, GREAT.z + GREAT.d / 2], 0, { w: 0.9, h: 13 }]),
    ['block', [LIBRARY.x, 0, LIBRARY.z], 0, { w: LIBRARY.w, d: LIBRARY.d, h: 7.6, roof: 'flat', rise: 1, steps: 8, door: 1, color: 0xdbd8cd, front: [...row(2, 5, wide, -9.2), { x: 0, w: 5, sill: 0, head: 6.4, pane: 'glass', bars: [0, 0] }, ...row(2, 5, wide, 9.2)], side: row(3, 5, wide), back: row(5, 5, wide) }],
    ['block', [HOUSE.x, 0, HOUSE.z], 0, { w: HOUSE.w, d: HOUSE.d, h: 5.4, skin: 'brick', color: 0xd9c3ab, roof: 'gable', rise: 4.6, steps: 3.4, door: 0, chimney: true, front: [{ ...small, x: -4.2 }, { x: 0, w: 2, sill: 0, head: 4.1, pane: 'door' }, { ...small, x: 4.2 }], side: [{ ...small, x: 0 }], back: row(3, 4, small) }],
    ['arcade', [11.6, 0, -14], 0, { n: 2, bay: 4.4, spring: 3, h: 5.4 }], ['roof', [11.6, 5.4, -16], 0, { w: 9.4, d: 5, rise: 1.5, kind: 'gable' }],
    ...([[2, 0], [11, 1], [20, 2], [42, 3]] as const).map(([x, of]): Step => ['stall', [x, 0, 9.2], 0, { of }]),
    ['pond', [POND.x, 0, POND.z], 0, POND], ['garden', [4, 0, 0], 0, { w: 13, d: 8 }], ['garden', [20, 0, 0], 0, { w: 13, d: 8 }], ['garden', [41.5, 0, 0], 0, { w: 13, d: 8 }],
    ['hedge', [-27, 0, 7.5], 0, { w: 9, d: 1.1 }], ['hedge', [-5, 0, 24.6], 0, { w: 12, d: 1.1 }], ['hedge', [-27, 0, 32], 0, { w: 13, d: 1.1 }],
    ['hedge', [-5.6, 0, 32], 0, { w: 11, d: 1.1 }], ['hedge', [-SITE.w / 2 + 1, 0, 0], 1, { w: 78, d: 1.2 }], ['hedge', [0, 0, -SITE.d / 2 + 1], 0, { w: 100, d: 1.2 }],
    ['bench', [-26.6, 0, 11], 1, {}], ['bench', [-10, 0, 8.4], 0, {}], ['bench', [10, 0, 20.6], 0, {}], ['bench', [20, 0, 20.6], 0, {}], ['bench', [36.5, 0, 6], 3, {}],
    ['growth', [0, 0, 0], 0, { kind: 'lantern', size: 1.7, spots: [...along(3, -21, 28, -21, 38), ...along(3, -11, 28, -11, 38), ...along(4, 0, 19.4, 27, 19.4), [35, 19.4], [44, 19.4], [27, 5], [35.4, 5], [-29, 6], [-3, 5.4]] }],
    ['growth', [0, 0, 0], 0, { kind: 'tree', size: 2.5, spots: [...along(9, -47, -36.4, 47, -36.4), ...along(6, -47.6, -26, -47.6, 34), [-41, 5], [-33, 4], [-46, 27], [-31, 36], [-40, 34], [4, 0], [20, 0], [41.5, 0], [30, 33], [38, 27], [46, 34], [47, 8], [3, 35.6], [48, -4], [27, 25]] }],
    ['growth', [0, 0, 0], 0, { kind: 'bush', size: 1.7, spots: [...along(4, 0, 0, 8, 0), ...along(4, 16, 0, 24, 0), ...along(4, 37.4, 0, 45.4, 0), ...along(3, -34, -4.2, -28.4, -4.2), ...along(3, -3.6, -4.2, 5, -5.4), ...around(6, POND.x, POND.z, 1, 0.4).map(([x, z]): [number, number] => [POND.x + (x - POND.x) * 13, POND.z + (z - POND.z) * 8.2]), [-46, 22.4], [-30.4, 23.4], [-45, 12], [-22, 36], [-9, 36]] }],
    ['person', [-12.6, 0.9, -3.4], 0, { kind: 'librarian', size: 1.6 }], ['person', [7, 0, 12.8], 0, { kind: 'reader', size: 1.6, lean: 3, seed: 1 }],
    ['person', [-9.6, 0, 22.4], 0, { kind: 'reader', size: 1.6, lean: -2.2, seed: 2 }], ['person', [26, 0, 3.6], 0, { kind: 'gardener', size: 1.6, lean: -0.8 }],
    ['person', [-31.6, 0, 26], 0, { kind: 'cat', size: 1.6, lean: 0.6 }], ['person', [-20.6, 0.15, 21], 0, { kind: 'bird', size: 1.6, lean: 1 }],
    ['person', [-19.2, 0.15, 21.8], 0, { kind: 'bird', size: 1.6, lean: 2, seed: 1 }],
    ['growth', [0, 0, 0], 0, { kind: 'glint', size: 1, spots: [[9, 19.4], [18, 19.4]] }],          // the two lamp posts beside the pond
  ],
}

export const PLACES: Record<Scale, Place> = { house, library, great, campus }
export const raise = (k: Kit, place: Place) => put(k, place.plan)
