// Small characters and plants made of boxes. They are decoration: nobody here is an agent at work, and the interface says so.
// Owner: art. The names below are used by the campus and do not change. How the boxes become one mesh is in art-boxes.ts.
//
// They move like a flip book: a gesture is a short list of positions, and between two gestures nothing is drawn.
import { Group, type Mesh } from '../../vendor/three.module.js'
import type { Season } from './ambient.js'
import { solid, type Box } from './art-boxes.js'

/** `group` stands on y = 0 and looks towards +z. step() moves it a little; true when it has to be drawn again. */
export interface Figure { group: Group; step(seconds: number): boolean }
export type Kind = 'librarian' | 'reader' | 'gardener' | 'agent' | 'cat' | 'bird'

const INK = 0x2f2936, PAPER = 0xefe8d6, PLUM = 0x8a6f9e, PLUM_LOW = 0x5f4b72, BLUE = 0x5b93b2, BLUE_LOW = 0x3c6780, SAGE = 0x86a679, SAGE_LOW = 0x5b7c5a, WOOD = 0x8d7a80, WOOD_LOW = 0x5a4b58, AMBER = 0xd9ab6c
const SKIN = [[0xe3bb9b, 0xd49a86], [0xb9835f, 0xa86a55], [0x8a5c45, 0x7a4a3e]], HAIR = [0x5a4048, 0x2f2a35, 0xa9a2a6, 0x7c5140]
const turned = (n: number, of: number) => ((Math.floor(n) % of) + of) % of

/** frame(t) says which position it is at the second t; pose(f) puts it there. It is only drawn again when the number changes. */
function alive(group: Group, seed: number, frame: (t: number) => number, pose: (f: number) => void): Figure {
  let t = turned(seed * 37, 97) / 7, last = frame(t)             // not all of them do the same thing at the same time
  pose(last)
  return { group, step(seconds) { t += seconds; const f = frame(t); if (f === last) return false; last = f; pose(f); return true } }
}
/** A gesture of `list.length` positions, `each` seconds long, that comes back every `every` seconds. Out of it, the position `rest`. */
const gesture = (t: number, every: number, each: number, list: number[], rest = 0) => list[Math.floor(t % every / each)] ?? rest
const breath = (t: number) => Math.floor(t / 1.5) & 1
const eyes = (y: number, z: number): Box[] => [[0.05, 0.075, 0.02, -0.1, y, z, INK], [0.05, 0.075, 0.02, 0.1, y, z, INK]]
const face = (skin: number[], y: number, z: number): Box[] => [...eyes(y, z), [0.07, 0.04, 0.02, -0.165, y - 0.07, z - 0.003, skin[1]], [0.07, 0.04, 0.02, 0.165, y - 0.07, z - 0.003, skin[1]]]

function librarian(seed: number): Figure {
  const v = turned(seed, 3), skin = SKIN[turned(seed, 3)], hair = HAIR[turned(seed + 2, 4)], lens = [0xe8d3c2, 0xcdab93, 0xb08d7b][v], group = new Group()
  const body = solid('librarian' + v, [
    [0.15, 0.1, 0.24, -0.11, 0, 0.04, WOOD_LOW], [0.15, 0.1, 0.24, 0.11, 0, 0.04, WOOD_LOW], [0.5, 0.28, 0.38, 0, 0.1, 0, PLUM_LOW], [0.44, 0.24, 0.33, 0, 0.36, 0, PLUM_LOW],
    [0.46, 0.42, 0.3, 0, 0.58, 0, PLUM], [0.15, 0.4, 0.02, 0, 0.6, 0.15, PAPER], [0.12, 0.32, 0.15, -0.285, 0.66, 0.03, PLUM, 0, 0, -0.1], [0.12, 0.32, 0.15, 0.285, 0.66, 0.03, PLUM, 0, 0, 0.1],
    [0.12, 0.12, 0.28, -0.27, 0.58, 0.17, PLUM], [0.12, 0.12, 0.28, 0.27, 0.58, 0.17, PLUM],
    [0.46, 0.09, 0.3, 0, 0.6, 0.33, BLUE], [0.4, 0.08, 0.27, -0.02, 0.69, 0.33, PAPER], [0.42, 0.1, 0.28, 0.02, 0.77, 0.33, SAGE]])
  const head = solid('librarian-head' + v, [
    [0.44, 0.4, 0.38, 0, 0, 0, skin[0]], [0.48, 0.13, 0.43, 0, 0.34, -0.01, hair], [0.48, 0.32, 0.1, 0, 0.06, -0.19, hair], [0.22, 0.2, 0.2, 0, 0.44, -0.12, hair], [0.14, 0.08, 0.03, -0.14, 0.3, 0.2, hair],
    [0.15, 0.13, 0.02, -0.1, 0.125, 0.19, lens], [0.15, 0.13, 0.02, 0.1, 0.125, 0.19, lens], ...face(skin, 0.15, 0.198)])
  head.position.y = 1
  group.add(body, head)
  return alive(group, seed, t => gesture(t, 9, 0.16, [2, 3, 3, 3, 3, 3, 3, 3, 2], breath(t)), f => {
    head.position.y = 1 + (f === 1 ? 0.014 : 0)
    head.rotation.y = f === 2 ? 0.25 : f === 3 ? 0.5 : 0
    body.scale.y = f === 1 ? 1.012 : 1
  })
}

function reader(seed: number): Figure {
  const v = turned(seed, 3), skin = SKIN[turned(seed + 1, 3)], hair = HAIR[turned(seed + 1, 4)], coat = [BLUE, SAGE, 0xb98a78][v], group = new Group()
  const body = solid('reader' + v, [
    [0.66, 0.15, 0.5, 0, 0, -0.06, WOOD], [0.6, 0.15, 0.46, 0.02, 0.15, -0.05, PLUM_LOW],                    // two big books are the stool
    [0.17, 0.15, 0.42, -0.12, 0.3, 0.14, 0x4a4f5e], [0.17, 0.15, 0.42, 0.12, 0.3, 0.14, 0x4a4f5e], [0.14, 0.3, 0.14, -0.12, 0.04, 0.3, 0x4a4f5e], [0.14, 0.3, 0.14, 0.12, 0.04, 0.3, 0x4a4f5e],
    [0.15, 0.09, 0.25, -0.12, 0, 0.35, WOOD_LOW], [0.15, 0.09, 0.25, 0.12, 0, 0.35, WOOD_LOW], [0.44, 0.46, 0.29, 0, 0.38, -0.05, coat], [0.12, 0.28, 0.14, -0.27, 0.52, 0.02, coat, 0, -0.35], [0.12, 0.28, 0.14, 0.27, 0.52, 0.02, coat, 0, -0.35],
    [0.11, 0.11, 0.24, -0.25, 0.52, 0.2, coat, 0.2], [0.11, 0.11, 0.24, 0.25, 0.52, 0.2, coat, -0.2],
    [0.25, 0.025, 0.32, -0.12, 0.6, 0.34, BLUE_LOW, 0, 0.35, -0.22], [0.25, 0.025, 0.32, 0.12, 0.6, 0.34, BLUE_LOW, 0, 0.35, 0.22], [0.22, 0.03, 0.28, -0.115, 0.62, 0.34, PAPER, 0, 0.35, -0.22], [0.22, 0.03, 0.28, 0.115, 0.62, 0.34, PAPER, 0, 0.35, 0.22]])
  const head = solid('reader-head' + v, [[0.42, 0.4, 0.38, 0, 0, 0, skin[0]], [0.46, 0.15, 0.42, 0, 0.32, -0.01, hair], [0.46, 0.26, 0.1, 0, 0.12, -0.18, hair], [0.3, 0.07, 0.05, -0.05, 0.3, 0.2, hair], ...eyes(0.13, 0.195)])
  const page = solid('reader-page', [[0.21, 0.012, 0.26, 0.105, 0, 0, 0xfffaf0]])
  head.position.set(0, 0.84, -0.01)
  page.position.set(0, 0.655, 0.34)
  page.rotation.order = 'XZY'
  page.rotation.x = 0.35
  group.add(body, head, page)
  return alive(group, seed, t => gesture(t, 7.5, 0.11, [2, 3, 4, 5, 6, 7], breath(t)), f => {
    head.rotation.set(f === 1 ? 0.3 : 0.26, f > 1 ? (f - 4.5) * -0.05 : 0, 0)
    page.visible = f > 1
    page.rotation.z = 0.25 + (f - 2) * 0.52                      // from the right side to the left
  })
}

function gardener(seed: number): Figure {
  const v = turned(seed, 3), skin = SKIN[turned(seed + 2, 3)], shirt = [PAPER, 0xc3a7b8, 0xa9c0c6][v], straw = 0xd8c08e, group = new Group()
  const body = solid('gardener' + v, [
    [0.18, 0.2, 0.27, -0.12, 0, 0.03, SAGE_LOW], [0.18, 0.2, 0.27, 0.12, 0, 0.03, SAGE_LOW], [0.42, 0.26, 0.2, 0, 0.18, 0, BLUE_LOW], [0.46, 0.2, 0.31, 0, 0.42, 0, BLUE_LOW],
    [0.45, 0.36, 0.29, 0, 0.6, 0, shirt], [0.3, 0.29, 0.02, 0, 0.6, 0.15, BLUE_LOW], [0.12, 0.38, 0.15, -0.29, 0.56, 0, shirt, 0, 0, -0.12], [0.3, 0.08, 0.32, 0, 0.93, 0, 0xb5665c]])
  const head = solid('gardener-head' + v, [[0.42, 0.42, 0.37, 0, 0, 0, skin[0]], [0.44, 0.2, 0.2, 0, 0.18, -0.1, HAIR[2]], [0.22, 0.06, 0.04, 0, 0.08, 0.19, HAIR[2]], ...eyes(0.17, 0.19), [0.76, 0.05, 0.66, 0, 0.42, -0.09, straw, 0, -0.2], [0.42, 0.18, 0.38, 0, 0.45, -0.1, straw, 0, -0.2], [0.44, 0.05, 0.4, 0, 0.46, -0.1, PLUM, 0, -0.2]])
  const arm = solid('gardener-arm' + v, [[0.12, 0.14, 0.4, 0, -0.07, 0.17, shirt], [0.12, 0.12, 0.1, 0, -0.06, 0.4, skin[0]], [0.26, 0.25, 0.26, 0, -0.3, 0.45, BLUE], [0.07, 0.07, 0.36, 0, -0.18, 0.7, BLUE, 0, -0.75], [0.16, 0.14, 0.06, 0, -0.06, 0.85, BLUE_LOW, 0, -0.75]])
  const drops = solid('gardener-drops', [[0.03, 0.09, 0.03, -0.04, 0.3, 0, 0xa9d3e6], [0.03, 0.09, 0.03, 0.05, 0.16, 0.03, 0xa9d3e6], [0.03, 0.09, 0.03, 0, 0.02, 0.05, 0xa9d3e6]])
  drops.castShadow = false
  head.position.y = 0.98
  arm.position.set(0.3, 0.86, 0.02)
  drops.position.set(0.3, 0.02, 0.98)
  group.add(body, head, arm, drops)
  return alive(group, seed, t => gesture(t, 8, 0.18, [2, 3, 4, 5, 4, 5, 4, 5, 4, 5, 4, 5, 3, 2], breath(t)), f => {
    arm.rotation.x = f < 2 ? 0 : f === 2 ? 0.18 : f === 3 ? 0.36 : 0.5
    head.rotation.x = f > 2 ? 0.2 : f === 1 ? 0.03 : 0
    drops.visible = f > 3
    drops.position.y = f === 5 ? 0.02 : 0.09
  })
}

/** A card cabinet that learned to walk: its hands are its drawers, and a quill is its antenna. */
function agent(seed: number): Figure {
  const v = turned(seed, 3), shell = [BLUE, SAGE, PLUM][v], group = new Group()
  const front = (x: number, y: number, wide = 0.27): Box[] => [[wide, 0.23, 0.03, x, y, 0.235, 0xa8959a], [0.15, 0.07, 0.02, x, y + 0.11, 0.255, PAPER], [0.06, 0.03, 0.03, x, y + 0.045, 0.26, AMBER]]
  const body = solid('agent' + v, [
    [0.2, 0.17, 0.28, -0.16, 0, 0.03, WOOD_LOW], [0.2, 0.17, 0.28, 0.16, 0, 0.03, WOOD_LOW],
    [0.66, 0.64, 0.46, 0, 0.15, 0, WOOD], [0.72, 0.06, 0.52, 0, 0.79, 0, WOOD_LOW], ...front(-0.15, 0.51), ...front(0, 0.24, 0.57)])
  const drawer = solid('agent-drawer', [[0.24, 0.17, 0.3, 0, 0.02, -0.16, WOOD_LOW], ...front(0, 0).map(b => [b[0], b[1], b[2], b[3], b[4], b[5] - 0.235, b[6]] as Box), [0.18, 0.12, 0.02, 0, 0.14, -0.08, PAPER]])
  const head = solid('agent-head' + v, [
    [0.5, 0.4, 0.4, 0, 0.01, 0, shell], [0.42, 0.05, 0.34, 0, 0.41, 0, shell], [0.4, 0.23, 0.02, 0, 0.12, 0.2, 0x26363f], [0.61, 0.15, 0.17, 0, 0.16, 0, WOOD_LOW],
    [0.025, 0.36, 0.025, 0.13, 0.42, -0.08, INK, 0, 0, -0.25], [0.1, 0.26, 0.03, 0.17, 0.56, -0.08, PAPER, 0, 0, -0.25]])
  const look = solid('agent-eyes', [[0.07, 0.1, 0.02, -0.09, -0.05, 0, 0xd6f0f5], [0.07, 0.1, 0.02, 0.09, -0.05, 0, 0xd6f0f5]]), smile = solid('agent-smile', [[0.08, 0.02, 0.02, 0, 0, 0, 0x9fc9d6]])
  drawer.position.set(0.15, 0.51, 0.235)
  head.position.y = 0.85
  look.position.set(0, 0.255, 0.212)
  smile.position.set(0, 0.145, 0.212)
  head.add(look, smile)
  group.add(body, drawer, head)
  return alive(group, seed, t => gesture(t, 10, 0.12, [4, 5, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 5, 4], gesture(t + 5, 3.7, 0.12, [2, 3, 2])), f => {
    look.scale.y = f === 2 ? 0.5 : f === 3 ? 0.15 : 1
    drawer.position.z = 0.235 + (f < 4 ? 0 : (f - 3) * 0.08)
    head.rotation.x = f > 4 ? 0.14 : 0
    head.rotation.z = f > 5 ? 0.1 : 0
  })
}

function cat(seed: number): Figure {
  const [fur, spot, paw, band] = [[0xf0e6d2, 0xc98f55, 0xfbf6ea, BLUE], [0x8d9aa3, 0x66747e, 0xe6e8e6, PLUM], [0x4a4252, 0x352f3d, 0xf0ebe0, SAGE]][turned(seed, 3)], v = turned(seed, 3), group = new Group()
  const body = solid('cat' + v, [
    [0.44, 0.3, 0.5, 0, 0, -0.1, fur], [0.36, 0.2, 0.4, 0, 0.26, -0.06, fur, 0, -0.25], [0.3, 0.05, 0.3, 0.02, 0.43, -0.12, spot, 0, -0.25], [0.12, 0.3, 0.12, -0.09, 0, 0.18, fur], [0.12, 0.3, 0.12, 0.09, 0, 0.18, fur],
    [0.13, 0.07, 0.17, -0.09, 0, 0.21, paw], [0.13, 0.07, 0.17, 0.09, 0, 0.21, paw], [0.13, 0.12, 0.26, -0.2, 0, 0.06, fur], [0.13, 0.12, 0.26, 0.2, 0, 0.06, spot], [0.34, 0.07, 0.3, 0, 0.44, 0.08, band], [0.09, 0.14, 0.02, 0, 0.32, 0.24, band]])
  const head = solid('cat-head' + v, [
    [0.42, 0.32, 0.34, 0, 0, 0, fur], [0.2, 0.18, 0.36, -0.12, 0.15, 0, spot], [0.2, 0.11, 0.05, 0, 0.03, 0.18, paw], [0.06, 0.035, 0.02, 0, 0.115, 0.205, 0xc58a98],
    [0.13, 0.1, 0.09, -0.14, 0.31, -0.01, spot], [0.07, 0.07, 0.08, -0.155, 0.41, -0.01, spot], [0.13, 0.1, 0.09, 0.14, 0.31, -0.01, fur], [0.07, 0.07, 0.08, 0.155, 0.41, -0.01, fur]])
  const look = solid('cat-eyes' + (v === 2 ? 2 : 0), [[0.06, 0.08, 0.02, -0.11, -0.04, 0, v === 2 ? 0xc7d99a : INK], [0.06, 0.08, 0.02, 0.11, -0.04, 0, v === 2 ? 0xc7d99a : INK]])
  const tail = solid('cat-tail' + v, [[0.1, 0.1, 0.3, 0, 0, -0.12, fur], [0.1, 0.24, 0.1, 0, 0.04, -0.25, fur], [0.1, 0.14, 0.1, 0, 0.26, -0.22, spot]])
  head.position.set(0, 0.5, 0.12)
  look.position.set(0, 0.2, 0.172)
  tail.position.set(0.05, 0.02, -0.32)
  head.add(look)
  group.add(body, head, tail)
  return alive(group, seed, t => gesture(t, 6.5, 0.17, [2, 3, 2, 1, 4, 5, 4, 1], gesture(t + 3, 4.3, 0.14, [6, 7, 6])), f => {
    tail.rotation.y = [0.5, 0.5, 0.75, 1.0, 0.25, 0, 0.5, 0.5][f]
    look.scale.y = f === 7 ? 0.15 : f === 6 ? 0.55 : 1
    head.rotation.z = f === 3 ? 0.08 : 0
  })
}

function bird(seed: number): Figure {
  const v = turned(seed, 3), [coat, low, breast] = [[BLUE, BLUE_LOW, 0xe9d9c2], [0xb5665c, 0x7c4a48, 0xecdcc8], [SAGE, SAGE_LOW, 0xf0e8d0]][v], group = new Group(), whole = new Group()
  const body = solid('bird' + v, [[0.19, 0.17, 0.28, 0, 0.09, 0, coat], [0.15, 0.13, 0.05, 0, 0.09, 0.14, breast], [0.04, 0.1, 0.2, -0.11, 0.13, -0.03, low], [0.04, 0.1, 0.2, 0.11, 0.13, -0.03, low], [0.09, 0.04, 0.2, 0, 0.17, -0.2, low, 0, 0.15], [0.02, 0.1, 0.02, -0.05, 0, 0.02, INK], [0.02, 0.1, 0.02, 0.05, 0, 0.02, INK]])
  const head = solid('bird-head' + v, [[0.16, 0.15, 0.15, 0, 0, 0.03, coat], [0.05, 0.04, 0.08, 0, 0.045, 0.13, AMBER], [0.17, 0.03, 0.03, 0, 0.08, 0.07, INK]])
  head.position.set(0, 0.24, 0.08)
  whole.add(body, head)
  group.add(whole)
  return alive(group, seed, t => gesture(t, 5.2, 0.12, [1, 2, 1, 2, 0, 0, 0, 3, 0, 3], gesture(t + 2, 3.1, 0.5, [4])), f => {
    whole.rotation.x = f === 1 ? 0.35 : f === 2 ? 0.7 : 0
    whole.position.set(0, f === 3 ? 0.09 : 0, f === 3 ? 0.05 : 0)
    head.rotation.y = f === 4 ? 0.7 : 0
  })
}

const MADE: Record<Kind, (seed: number) => Figure> = { librarian, reader, gardener, agent, cat, bird }
/** The same kind and seed is always the same character. Seeds change the colours and the moment of each gesture. */
export const figure = (kind: Kind, seed = 0): Figure => MADE[kind](seed)

// --- plants ----------------------------------------------------------------------------------------------------------------------------------
const dice = (seed: number) => { let n = Math.imul(seed + 7, 0x9e3779b1) >>> 0; return () => { n = Math.imul(n ^ n >>> 15, n | 1); n ^= n + Math.imul(n ^ n >>> 7, n | 61); return ((n ^ n >>> 14) >>> 0) / 4294967296 } }
const BARK = 0x7a6660, BARK_LOW = 0x5d4d4d, WHITE = 0xf2f6f7, WHITE_LOW = 0xd5e0e8
type Tones = [number, number, number]
const ROUND: Record<Season, Tones> = { spring: [0xc191ac, 0xdfb7c9, 0xf4dfe6], summer: [0x4d7350, 0x688f60, 0x8bae76], autumn: [0x9a5542, 0xbf7a47, 0xdaa561], winter: [0, 0, 0] }
const WIDE: Record<Season, Tones> = { spring: [0x7a63a4, 0x9a84c1, 0xbfb0dc], summer: [0x587d5b, 0x7a9d69, 0xa0bb82], autumn: [0x94703f, 0xb98f4e, 0xd8b973], winter: [0, 0, 0] }      // a jacaranda
const POINTED: Tones = [0x34544a, 0x44695a, 0x5a806a]

/** A crown: boxes over an egg, dark below and light above, each one turned a little. */
function crown(roll: () => number, tones: Tones, n: number, at: [number, number, number], size: [number, number, number], box: number): Box[] {
  const out: Box[] = [[size[0] * 1.15, size[1] * 1.1, size[2] * 1.15, at[0], at[1] - size[1] * 0.55, at[2], tones[0], 0.4]]
  for (let i = 0; i < n; i++) {
    const y = 1 - 2 * (i + 0.5) / n, r = Math.sqrt(1 - y * y), a = i * 2.39996 + roll() * 0.5, b = box * (0.75 + roll() * 0.55), tone = y + roll() * 0.7 - 0.35
    out.push([b, b * (0.75 + roll() * 0.3), b, at[0] + Math.cos(a) * r * size[0] * 0.82, at[1] + y * size[1] * 0.82 - b / 2, at[2] + Math.sin(a) * r * size[2] * 0.82, tones[tone > 0.35 ? 2 : tone > -0.35 ? 1 : 0], roll() * 1.5, (roll() - 0.5) * 0.3])
  }
  return out
}
/** A branch from a point, with its direction, and the snow that it holds. */
function branch(x: number, y: number, z: number, long: number, turn: number, lean: number, thick: number): Box[] {
  const h = Math.cos(lean) * long / 2, r = Math.sin(lean) * long / 2, cx = x + Math.sin(turn) * r, cz = z + Math.cos(turn) * r, cy = y + h
  return [[thick, long, thick, cx, cy - long / 2, cz, BARK, turn, lean], [thick * 1.15, long * 0.84, thick * 0.7, cx - Math.sin(turn) * thick * 0.5, cy - long * 0.42 + thick * 0.5, cz - Math.cos(turn) * thick * 0.5, WHITE, turn, lean]]
}

function grown(season: Season, kind: number): Box[] {
  const roll = dice(kind * 5 + 3), form = kind % 3, winter = season === 'winter'
  if (form === 1) {                                             // a cypress: it keeps its leaves
    const out: Box[] = [[0.2, 0.4, 0.2, 0, 0, 0, BARK_LOW]], tall = 2.9 + roll() * 0.7
    for (let k = 0; k < 9; k++) {
      const u = k / 9, w = (0.82 * Math.sin(Math.PI * (0.22 + u * 0.72)) + 0.08) * (0.95 + roll() * 0.1)
      out.push([w, tall / 9 + 0.12, w, (roll() - 0.5) * 0.06, 0.28 + u * tall, (roll() - 0.5) * 0.06, POINTED[k % 3 === 1 ? 1 : k < 4 ? 0 : 2], roll() * 1.5])
      if (winter && k % 2) out.push([w * 0.95, 0.06, w * 0.95, 0.03, 0.28 + (k + 1) / 9 * tall + 0.1, 0.03, k % 4 === 1 ? WHITE_LOW : WHITE, roll() * 1.5])
    }
    return out
  }
  const wide = form === 2, trunk = wide ? 0.95 : 1.15, top = trunk + (wide ? 0.95 : 1.05) + roll() * 0.25
  const out: Box[] = [[0.32, 0.12, 0.32, 0, 0, 0, BARK_LOW, 0.5], [0.22, trunk + 0.4, 0.22, 0, 0, 0, BARK, 0.2]]
  if (winter) {
    for (let k = 0; k < 8; k++) {
      const a = k * 2.4 + roll() * 0.5, y = trunk * 0.7 + k * 0.2, long = (wide ? 1.5 : 1.4) - k * 0.1, lean = (wide ? 0.95 : 0.66) - k * 0.04, u = 0.55 * long
      out.push(...branch(0, y, 0, long, a, lean, 0.12 - k * 0.006))
      if (k < 6) out.push(...branch(Math.sin(a) * Math.sin(lean) * u, y + Math.cos(lean) * u, Math.cos(a) * Math.sin(lean) * u, 0.62, a + (k % 2 ? 1.2 : -1.2), 0.6, 0.065))
    }
    out.push([0.13, 1.3, 0.13, 0, trunk + 0.3, 0, BARK, 0.6], [0.62, 0.05, 0.56, 0, 0.01, 0, WHITE, 0.3])
    return out
  }
  out.push([0.12, 0.9, 0.12, 0.22, trunk - 0.1, 0.06, BARK, 1.3, 0.55], [0.12, 0.9, 0.12, -0.24, trunk - 0.1, -0.04, BARK, -1.5, 0.55])
  const tones = (wide ? WIDE : ROUND)[season], leaf = season === 'spring' ? 0x8fb07c : tones[2]
  out.push(...crown(roll, tones, 38, [0, top, 0], wide ? [1.2, 0.64, 1.1] : [0.94, 0.9, 0.92], 0.47))
  if (wide) out.push(...crown(roll, tones, 14, [0.55, top + 0.42, -0.2], [0.62, 0.42, 0.56], 0.36))
  else out.push(...crown(roll, tones, 14, [-0.2, top + 0.68, 0.1], [0.55, 0.46, 0.55], 0.36))
  for (let k = 0; k < 8; k++) { const a = roll() * 6.28, r = (wide ? 1.12 : 0.92) * (0.85 + roll() * 0.2), y = top + (roll() - 0.35) * 0.8; out.push([0.15, 0.13, 0.15, Math.cos(a) * r, y, Math.sin(a) * r, leaf, roll() * 1.5]) }
  if (season === 'autumn' || season === 'spring') for (let k = 0; k < 9; k++) { const a = roll() * 6.28, r = 0.4 + roll() * 1.1; out.push([0.13, 0.025, 0.1, Math.cos(a) * r, 0.01, Math.sin(a) * r, tones[1 + k % 2], roll() * 3]) }
  return out
}

function planted(season: Season, kind: number): Box[] {
  const roll = dice(kind * 11 + 29), tones: Tones = ({ spring: [0x54795a, 0x6e9569, 0x8fb381], summer: [0x4b7050, 0x61895d, 0x7fa56f], autumn: [0x6f6a45, 0x8d8152, 0xab9a64], winter: [0x4d6257, 0x63786b, 0x7b8f80] } as Record<Season, Tones>)[season]
  const out = crown(roll, tones, 18, [0, 0.3, 0], [0.52, 0.32, 0.44], 0.27).map(b => { b[4] = Math.max(0, b[4]); return b }), few = { spring: [0xf3e3ec, 0xbda3d4], summer: [0xf3ecd9, 0xf3ecd9], autumn: [0xa8503f, 0xa8503f], winter: [0xa8503f, 0xa8503f] }[season]
  for (let k = 0; k < (season === 'summer' ? 4 : 9); k++) { const a = roll() * 6.28, r = 0.4 + roll() * 0.12; out.push([0.08, 0.08, 0.08, Math.cos(a) * r, 0.24 + roll() * 0.3, Math.sin(a) * r * 0.85, few[(kind + k) % 2], roll()]) }
  if (season === 'winter') for (let k = 0; k < 5; k++) out.push([0.3 + roll() * 0.16, 0.07, 0.26 + roll() * 0.12, (roll() - 0.5) * 0.55, 0.5 + roll() * 0.09, (roll() - 0.5) * 0.45, k % 2 ? WHITE : WHITE_LOW, roll() * 1.5])
  return out
}

const rooted = (mesh: Mesh): Group => { const g = new Group(); g.add(mesh); return g }
/** Six trees for each season: two round, two cypresses and two wide ones. The seed chooses; one mesh each. */
export const tree = (season: Season, seed = 0): Group => { const k = turned(seed, 6); return rooted(solid(`tree-${season}-${k}`, () => grown(season, k))) }
export const bush = (season: Season, seed = 0): Group => { const k = turned(seed, 4); return rooted(solid(`bush-${season}-${k}`, () => planted(season, k))) }
