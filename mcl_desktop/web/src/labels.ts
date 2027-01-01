// Where the names of a scene go: each one as near as it can be to what it names, never over another name, over a control or over what has to be seen.
// Only numbers, in points of the screen, so that it can be checked without drawing. Owner: campus.
export interface Box { x0: number; y0: number; x1: number; y1: number }
/** A name: the point under the middle of its lower side when nothing is in the way, and its measured size. The ones of a lower `rank` choose first; `must` is shown even without room.
    `point` is the height of what it names, when that is not under it: a name can also hang. */
export interface Name { key: string; x: number; y: number; w: number; h: number; rank: number; must?: boolean; point?: number }
/** The outline of something that a name must not cover, corner by corner. The name with the same `key` is of that thing, and may. */
export interface Outline { key: string; line: [number, number][] }
/** Where it is and how far from its point. `lead` is where a line has to end to say of what it is: null when it is near enough. */
export interface Put { x: number; y: number; dx: number; dy: number; lead: [number, number] | null }

const EDGE = 6, GAP = 3, FAR = 26
/** The places that a name tries, from the best to the worst: up or down by sixths of its height, and to a side by eighths of its width, but always over its point. To slide is better than to go so far that it needs a line. */
const TRY = [0, 1, -1, 2, -2, 3, -3, 4, -4].flatMap(side => Array.from({ length: 49 }, (_, k) => [side / 8, (k - 24) / 6] as const)).map(([a, b]) => ({ a, b, far: Math.abs(b) + Math.abs(a) * 1.6 + (Math.abs(b) > 0.6 ? 0.8 : 0) + (b > 0 ? 0.02 : 0) })).sort((p, q) => p.far - q.far)

const boxOf = (line: [number, number][]): Box => ({ x0: Math.min(...line.map(p => p[0])), x1: Math.max(...line.map(p => p[0])), y0: Math.min(...line.map(p => p[1])), y1: Math.max(...line.map(p => p[1])) })
const apart = (a: Box, b: Box, gap: number) => a.x1 + gap <= b.x0 || b.x1 + gap <= a.x0 || a.y1 + gap <= b.y0 || b.y1 + gap <= a.y0
/** A box and a convex outline do not touch if some side of the outline leaves the box outside. */
function clear(b: Box, line: [number, number][], gap = GAP): boolean {
  const [cx, cy] = [0, 1].map(k => line.reduce((n, p) => n + p[k], 0) / line.length)
  return line.some(([x, y], i) => {
    const [u, v] = line[(i + 1) % line.length], long = Math.hypot(u - x, v - y)
    if (long < 0.01) return false
    let nx = (v - y) / long, ny = (x - u) / long
    if (nx * (cx - x) + ny * (cy - y) > 0) { nx = -nx; ny = -ny }                                // it looks out
    return Math.min(...[[b.x0, b.y0], [b.x1, b.y0], [b.x1, b.y1], [b.x0, b.y1]].map(([p, q]) => (p - x) * nx + (q - y) * ny)) >= gap
  })
}
/** From a name to its point, the first place that is already in what it names. Null when that is so near that nobody doubts. */
function thread(b: Box, x: number, y: number, own: [number, number][][]): [number, number] | null {
  const from = [Math.max(b.x0 + 8, Math.min(b.x1 - 8, x)), y > b.y1 ? b.y1 : y < b.y0 ? b.y0 : y]
  for (let t = 0; t <= 1; t += 0.05) {
    const p = from[0] + (x - from[0]) * t, q = from[1] + (y - from[1]) * t
    if (t < 1 - 1e-9 && !own.some(line => covers({ x0: p - 0.5, x1: p + 0.5, y0: q - 0.5, y1: q + 0.5 }, line))) continue
    return Math.hypot(p - from[0], q - from[1]) > FAR ? [p, q] : null
  }
  return Math.hypot(x - from[0], y - from[1]) > FAR ? [x, y] : null
}
export const covers = (b: Box, line: [number, number][]) => !apart(b, boxOf(line), 0) && !clear(b, line, 0)

/** `before` is where each one was, from its point: it stays there while it is free, so that a name does not jump when the picture is carried. */
export function settle(names: Name[], outlines: Outline[], controls: Box[], frame: { w: number; h: number }, before: Map<string, { dx: number; dy: number }> = new Map()): Map<string, Put | null> {
  const middle = names.reduce((n, a) => n + a.x, 0) / Math.max(1, names.length), out = new Map<string, Put | null>(), taken = [...controls], solid = outlines.map(o => ({ ...o, box: boxOf(o.line) }))
  // first the ones that matter most; then the nearest to whoever looks, which are the lowest ones; and in one row, from its middle to its ends
  const turn = [...names].sort((a, b) => a.rank - b.rank || Math.round(b.y / 12) - Math.round(a.y / 12) || Math.abs(a.x - middle) - Math.abs(b.x - middle) || (a.key < b.key ? -1 : 1))
  for (const n of turn) {
    const at = (dx: number, dy: number): Put & Box => {
      const x = Math.max(n.w / 2 + EDGE, Math.min(frame.w - n.w / 2 - EDGE, n.x + dx)), y = Math.max(n.h + EDGE, Math.min(frame.h - EDGE, n.y + dy))
      return { x, y, dx: x - n.x, dy: y - n.y, lead: null, x0: x - n.w / 2, x1: x + n.w / 2, y0: y - n.h, y1: y }
    }
    const free = (b: Box) => taken.every(t => apart(b, t, GAP)) && solid.every(o => o.key === n.key || apart(b, o.box, GAP) || clear(b, o.line)), was = before.get(n.key)
    let spot: (Put & Box) | null = null
    if (was && Math.abs(was.dx) <= n.w * 0.75) { const b = at(was.dx, was.dy); if (free(b)) spot = b }
    for (let i = 0; !spot && i < TRY.length; i++) { const b = at(TRY[i].a * n.w, TRY[i].b * n.h); if (free(b)) spot = b }
    if (!spot && n.must) { const b = at(0, 0); spot = b }
    if (!spot) { out.set(n.key, null); continue }
    taken.push({ x0: spot.x0, x1: spot.x1, y0: spot.y0, y1: spot.y1 })
    out.set(n.key, { x: spot.x, y: spot.y, dx: spot.dx, dy: spot.dy, lead: thread(spot, n.x, n.point ?? n.y, solid.filter(o => o.key === n.key).map(o => o.line)) })
  }
  return out
}
