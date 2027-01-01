// Numbers without Three.js, so that they can be checked without drawing: where each book stands, where each building is and where a person can walk.
import type { RoomBook } from './messages.js'

// --- the bookcase of the house ---------------------------------------------------------------------------------------
export const BAYS = 3, ROWS = 4, BAY_WIDTH = 3.5, ROW_HEIGHT = 1.18, GAP = 0.03
export const ROW_ORDER = [2, 1, 3, 0]                            // eye level first
export interface Place { index: number; bay: number; row: number; x: number; width: number; height: number }

export function arrange(books: RoomBook[]): Place[] {
  const used = Array.from({ length: BAYS }, () => ROW_ORDER.map(() => 0))
  const out: Place[] = []
  books.forEach((b, index) => {
    const width = 0.24 + b.width * 0.13, height = 0.74 + b.height * 0.24
    const bays = b.slot === null ? [2, 1, 0] : [b.slot]          // a collection without its own colour fills what is free
    for (const bay of bays) {
      const k = used[bay].findIndex(x => x + width <= BAY_WIDTH - 0.2)
      if (k < 0) continue
      out.push({ index, bay, row: ROW_ORDER[k], x: used[bay][k] + width / 2, width, height })
      used[bay][k] += width + GAP
      return
    }
  })
  return out                                                    // a book without room is not here, and the interface says how many are shown
}

// --- the plan: the campus and its three buildings, which the small map draws with the same numbers ---------------------
export interface Block { x: number; z: number; w: number; d: number; h: number }
export const SITE = { w: 104, d: 80 }
export const HOUSE: Block = { x: -38, z: 17, w: 14, d: 9.5, h: 6.2 }
export const LIBRARY: Block = { x: 31, z: -20, w: 30, d: 19, h: 9 }
export const GREAT: Block = { x: -16, z: -20, w: 46, d: 28, h: 17 }
export const PLAZA = { x: -16, z: 16, r: 10 }, POND = { x: 15, z: 28, w: 20, d: 11 }

// --- walking -----------------------------------------------------------------------------------------------------------
export interface Area { x0: number; x1: number; z0: number; z1: number; y0: number; y1: number }        // a floor: y0 is its height at z0 and y1 at z1
export interface Solid { x0: number; y0: number; z0: number; x1: number; y1: number; z1: number }
export interface Feet { x: number; y: number; z: number }
const AROUND = 0.45, STEP = 0.3, UP = 0.75

/** From where somebody stands, as far as the floor and the furniture allow. Against a wall it slides along it. */
export function walk(from: Feet, dx: number, dz: number, ground: Area[], solids: Solid[]): Feet {
  const stand = (x: number, z: number, y: number): Feet | null => {
    let best: number | null = null
    for (const a of ground) if (x >= a.x0 && x <= a.x1 && z >= a.z0 && z <= a.z1) {
      const h = a.y0 + (a.y1 - a.y0) * (z - a.z0) / Math.max(0.001, a.z1 - a.z0)
      if (Math.abs(h - y) <= UP && (best === null || Math.abs(h - y) < Math.abs(best - y))) best = h
    }
    if (best === null || solids.some(s => x > s.x0 - AROUND && x < s.x1 + AROUND && z > s.z0 - AROUND && z < s.z1 + AROUND && best! + 0.35 < s.y1 && best! + 2 > s.y0)) return null
    return { x, y: best, z }
  }
  const n = Math.max(1, Math.ceil(Math.hypot(dx, dz) / STEP))
  let at = from
  for (let k = 0; k < n; k++) {
    const next = stand(at.x + dx / n, at.z + dz / n, at.y) ?? stand(at.x + dx / n, at.z, at.y) ?? stand(at.x, at.z + dz / n, at.y)
    if (!next) break
    at = next
  }
  return at
}
