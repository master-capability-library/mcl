// Pixel art made by hand with small functions: every texture of the room is painted here, point by point. No image file is loaded.
// Owner: art. The ones that take an Air change with the season, the weather and the hour; the others only with the colours that they are given.
import { DataTexture, LinearMipmapLinearFilter, NearestFilter, RepeatWrapping, SRGBColorSpace } from '../../vendor/three.module.js'
import type { Air } from './ambient.js'
import { mix, skyAt, whiteness, type Rgb } from './art-sky.js'

export type { Rgb }
export const rgb = (hex: number): Rgb => [hex >> 16 & 255, hex >> 8 & 255, hex & 255]
const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5]
export const dither = (x: number, y: number) => (BAYER[(y & 3) * 4 + (x & 3)] + 0.5) / 16
export const noise = (x: number, y: number) => { let n = Math.imul(x * 374761393 + y * 668265263 ^ 0x5bd1e995, 1274126177); n ^= n >>> 15; return (n >>> 0) % 1000 / 1000 }

export function paint(width: number, height: number, color: (x: number, y: number) => Rgb, repeat?: [number, number]): DataTexture {
  const data = new Uint8Array(width * height * 4)
  for (let y = 0; y < height; y++) for (let x = 0; x < width; x++) {
    const [r, g, b] = color(x, height - 1 - y)                   // y grows downwards for the painter
    data.set([r, g, b, 255], (y * width + x) * 4)
  }
  const t = new DataTexture(data, width, height)
  t.magFilter = t.minFilter = NearestFilter
  t.colorSpace = SRGBColorSpace
  if (repeat) {                                                 // what repeats is also seen from far away: there its points are averaged, so that they do not shiver
    t.wrapS = t.wrapT = RepeatWrapping
    t.repeat.set(...repeat)
    t.minFilter = LinearMipmapLinearFilter
    t.generateMipmaps = true
  }
  t.needsUpdate = true
  return t
}

export const tiles = (a: number, b: number, joint: number, inlay: number) => paint(32, 32, (x, y) => {
  const u = x % 16, v = y % 16, odd = ((x >> 4) + (y >> 4)) % 2
  if (u === 0 || v === 0) return rgb(joint)
  if (Math.abs(u - 8) + Math.abs(v - 8) < 3 && !odd) return rgb(inlay)
  const base = rgb(odd ? a : b), d = noise(x, y) > 0.86 ? 7 : 0
  return [base[0] + d, base[1] + d, base[2] + d]
}, [7, 4.5])

export const planks = (base: number, repeat: [number, number]) => paint(32, 16, (x, y) => {
  const row = y >> 2, seam = (x + row * 11) % 32 === 0 || y % 4 === 0, c = rgb(base), d = seam ? -22 : noise(x >> 2, row) * 18 - 9
  return [c[0] + d, c[1] + d, c[2] + d].map(n => Math.max(0, Math.min(255, n))) as Rgb
}, repeat)

export const rug = (field: number, line: number, spot: number) => paint(48, 32, (x, y) => {
  const edge = Math.min(x, y, 47 - x, 31 - y)
  if (edge === 0) return rgb(spot)
  if (edge === 2 || edge === 4) return rgb(line)
  const u = Math.abs((x + 4) % 12 - 6), v = Math.abs((y + 2) % 12 - 6)
  return u + v === 5 ? rgb(line) : u + v < 2 ? rgb(spot) : rgb(field)
})

/** The view from the window: hills and a sky in steps, with an ordered dither between them. */
export const view = (dusk: boolean) => paint(56, 50, (x, y) => {
  const sky = (dusk ? [0x1d2f45, 0x33506b, 0x5f7f97, 0xa79bb0, 0xe0b490] : [0x7fb2cc, 0x98c4d6, 0xb4d6df, 0xd0e4e2, 0xe9efe2]).map(rgb)
  const far = 33 + Math.round(3 * Math.sin(x / 9) + 1.4 * Math.sin(x / 3.1)), near = 41 + Math.round(2 * Math.sin(x / 7 + 2))
  if (y > near) return rgb(dusk ? 0x22382f : 0x5d8763)
  if (y > near - 6 && x % 9 === 4 || y > near - 4 && Math.abs(x % 9 - 4) === 1) return rgb(dusk ? 0x1a2c27 : 0x47704f)
  if (y > far) return rgb(dusk ? 0x3d5560 : 0x8db09b)
  if (dusk && (x - 36) ** 2 + (y - 10) ** 2 < 20) return rgb((x - 34) ** 2 + (y - 9) ** 2 < 11 ? 0xf3ead2 : 0xd8cfc0)
  if (dusk && y < 20 && noise(x, y) > 0.985) return rgb(0xdfe7ea)
  const t = Math.min(3.999, y / 37 * 4), k = Math.floor(t)
  return sky[t - k > dither(x, y) ? k + 1 : k]
})

// --- outside -------------------------------------------------------------------------------------------------------------------------------
const plus = (c: Rgb, d: number): Rgb => [c[0] + d, c[1] + d, c[2] + d].map(n => Math.max(0, Math.min(255, n))) as Rgb
/** Soft spots that repeat every `size` points: noise() mixed between the corners of a grid of `n` by `n`. */
function spots(x: number, y: number, size: number, n: number, seed: number): number {
  const u = x / size * n, v = y / size * n, i = Math.floor(u), j = Math.floor(v), a = u - i, b = v - j, at = (p: number, q: number) => noise(p % n + seed, q % n + seed * 3)
  const f = a * a * (3 - 2 * a), g = b * b * (3 - 2 * b)
  return (at(i, j) * (1 - f) + at(i + 1, j) * f) * (1 - g) + (at(i, j + 1) * (1 - f) + at(i + 1, j + 1) * f) * g
}
const SNOW: Rgb[] = [[205, 217, 227], [226, 234, 239], [243, 247, 248]]
/** Snow in spots over any colour: more of it when the ground is whiter. */
const snowed = (c: Rgb, x: number, y: number, size: number, white: number): Rgb => {
  if (!white) return c
  const k = white < 1 ? spots(x, y, size, 8, 5) * 0.5 + spots(x, y, size, 16, 9) * 0.5 + white * 1.1 - 0.98 + (dither(x, y) - 0.5) * 0.16 : 1      // small spots, so that nobody sees the texture repeat
  if (k < 0.02) return c
  const soft = spots(x, y, size, 4, 31) * 0.6 + spots(x, y, size, 16, 3) * 0.4 + (dither(x, y) - 0.5) * 0.2     // it is not one white: it has its own hollows
  return SNOW[k < 0.08 || soft < 0.34 ? 0 : soft < 0.56 ? 1 : 2]
}
const LAWN = { spring: [0x739f66, 0x7faa6d, 0x90b97b], summer: [0x638f5c, 0x6d9861, 0x7da46b], autumn: [0x848857, 0x918f60, 0xa0986b], winter: [0x7e9184, 0x8a9b8d, 0x99a89a] }
const LOOSE = { spring: [0xf6eff2, 0xc6a9d8, 0xf0d08c], summer: [0xf3ecd9, 0x9ec7dc], autumn: [0xc07a48, 0xa3594c, 0xd9ab63], winter: [] }

export const grass = (air: Air, repeat: [number, number]) => paint(64, 64, (x, y) => {
  const tones = LAWN[air.season].map(rgb), k = spots(x, y, 64, 5, 2) * 1.6 + spots(x, y, 64, 16, 8) * 0.8 + (dither(x, y) - 0.5) * 0.5
  let c = tones[k > 1.45 ? 2 : k > 0.95 ? 1 : 0]
  const u = x >> 2, v = y >> 2, n = noise(u + 31, v), a = x & 3, b = y & 3                                  // one cell of 4 by 4 may have a tuft or something loose
  if (n > 0.8) { if ((a === 1 && b > 0) || (b === 1 && (a === 0 || a === 2))) c = b === 3 || a === 1 && b === 2 ? plus(tones[0], -12) : plus(tones[2], 8) }
  const few = LOOSE[air.season], w = noise(u, v + 57)
  if (few.length && w > (air.season === 'autumn' ? 0.9 : 0.945)) { const what = rgb(few[Math.floor(noise(u + 9, v + 9) * few.length)]); if (a === 2 && b === 1) c = plus(what, 6); else if (a === 1 && b === 2 || air.season === 'autumn' && a === 2 && b === 2) c = plus(what, -26) }
  if (air.weather === 'rain') c = plus(c, -14)
  if (air.weather === 'snow' && n > 0.9 && a === 1 && b < 3) return plus(c, 24)          // a few blades come out of the snow
  return snowed(c, x, y, 64, whiteness(air))
}, repeat)

/** Flat stones of several widths, in rows. */
export const path = (air: Air, base: number, repeat: [number, number]) => {
  const shine = skyAt(air).bands[4], some = whiteness(air) * 0.8
  return paint(64, 64, (x, y) => {
    const row = y >> 3, v = y & 7, shift = Math.floor(noise(row, 3) * 16), cuts = [0, 11, 20, 34, 43, 55, 64], p = (x + shift) % 64, i = cuts.findIndex(q => q > p) - 1, u = p - cuts[i], end = cuts[i + 1] - cuts[i]
    const b = rgb(base), wet = air.weather === 'rain' ? 1 : 0
    const white = air.weather === 'snow' ? 0.72 : 0, trodden = (c: Rgb): Rgb => white ? mix(c, [214, 224, 231], white) : snowed(c, x, y, 64, some)     // people walk here
    if (!u || !v) return trodden(plus(b, -34 - wet * 16))
    let c = plus(b, noise(i + 5, row + 20) * 20 - 10 - wet * 24)
    if (v === 1 || u === 1) c = plus(c, 9)
    if (v === 7 || u === end - 1) c = plus(c, -9)
    if (noise(x, y) > 0.93) c = plus(c, -11)
    if (wet && spots(x, y, 64, 6, 4) > 0.66) c = mix(c, shine, 0.3 + (dither(x, y) > 0.5 ? 0.12 : 0))      // a puddle that shows the sky
    return trodden(c)
  }, repeat)
}

/** Rounded tiles, each row over the one below. */
export const roof = (air: Air, base: number, repeat: [number, number]) => paint(32, 32, (x, y) => {
  const row = y >> 3, v = y & 7, p = (x + (row & 1) * 4) % 32, i = p >> 3, u = p & 7, b = rgb(base), wet = air.weather === 'rain' ? -14 : 0
  const round = v === 7 && (u === 1 || u === 7) || v === 6 && u === 0, c = plus(b, noise(i, row + 40) * 22 - 11 + wet)
  if (air.weather === 'snow') return u === 0 || round || v === 0 ? mix(plus(b, 10), SNOW[0], 0.62) : SNOW[v === 7 ? 0 : noise(i, row + 40) > 0.5 ? 2 : 1]
  if (u === 0 || round) return plus(b, -30 + wet)
  if (v === 0) return plus(b, -20 + wet)                         // the shadow of the row above
  if (v === 7) return plus(c, -16)
  const tile = u === 2 && v > 1 ? plus(c, 13) : c
  return whiteness(air) && noise(i + 3, row + 70) > 0.52 && v < 6 && u > 1 && dither(x, y) > (v - 2) * 0.2 ? SNOW[v < 3 ? 2 : 1] : tile
}, repeat)

/** Cut stone in rows, one half block of difference between them. */
export const stone = (base: number, repeat: [number, number]) => paint(48, 32, (x, y) => {
  const row = y >> 3, v = y & 7, p = (x + (row & 1) * 8) % 48, i = Math.floor(p / 16), u = p % 16, b = rgb(base)
  if (!u || !v) return plus(b, -20)
  const c = plus(b, noise(i + 2, row + 60) * 14 - 7)
  return v === 1 || u === 1 ? plus(c, 8) : v === 7 || u === 15 ? plus(c, -7) : noise(x, y) > 0.94 ? plus(c, -9) : c
}, repeat)

export const brick = (base: number, joint: number, repeat: [number, number]) => paint(32, 32, (x, y) => {
  const row = y >> 2, v = y & 3, p = (x + (row & 1) * 4) % 32, i = p >> 3, u = p & 7
  if (!u || !v) return rgb(joint)
  const c = plus(rgb(base), noise(i + 7, row) * 30 - 15)
  return v === 1 ? plus(c, 9) : c
}, repeat)

/** Still water: the colour of the sky, deeper, with short lines of light. When it snows it is ice: grey and blue, so that it is seen apart from the snow around it. */
export const water = (air: Air, repeat: [number, number]) => {
  const s = skyAt(air), ice = air.weather === 'snow', deep = mix(s.bands[1], [38, 86, 104], ice ? 0.42 : 0.5), pale = mix(s.bands[3], ice ? [240, 246, 248] : deep, ice ? 0.5 : 0.3)
  return paint(48, 48, (x, y) => {
    const k = spots(x, y, 48, 3, 6) * 0.8 + spots(x, y, 48, 6, 1) * 0.4 + (dither(x, y) - 0.5) * 0.3
    let c = mix(deep, pale, k > 0.75 ? 0.5 : k > 0.5 ? 0.26 : 0.06)
    if (ice) return Math.abs((x + Math.round(3 * noise(y >> 2, 1)) + (y >> 1)) % 24 - 12) === 0 ? mix(c, [255, 255, 255], 0.62) : mix(c, [226, 236, 241], 0.16)
    const row = y >> 2, from = Math.floor(noise(row, 17) * 48), far = (x - from + 48) % 48                       // one line in each row of four, of its own length
    if ((y & 3) === 1 && far < 4 + noise(row, 18) * 9) c = mix(c, s.bands[4], air.weather === 'rain' ? 0.35 : 0.62)
    if ((y & 3) === 2 && far > 1 && far < 3 + noise(row, 18) * 6) c = plus(c, -10)
    if (air.weather === 'rain' && noise(x >> 1, y >> 1) > 0.965) c = mix(c, s.bands[4], 0.5)
    return c
  }, repeat)
}

/** A window of a building, seen from the garden: by day it shows the sky, and at night a room with books. */
export const glass = (air: Air, repeat: [number, number] = [1, 1]) => {
  const s = skyAt(air), on = s.lamps > 0.3 ? Math.max(0.8, s.lamps) : 0, frame = rgb(0xd9d3c4), shade = 1 - s.night * 0.45
  return paint(20, 28, (x, y) => {
    if (x === 0 || x === 19 || y === 0 || y > 25) return mix([0, 0, 0], plus(frame, y === 26 ? 10 : y === 27 ? -30 : 0), shade)
    if (x === 9 || x === 10 || y === 9 || y === 18) return mix([0, 0, 0], plus(frame, x === 10 || y === 18 ? -26 : -8), shade)
    const day = mix(mix(s.bands[1], [52, 78, 92], 0.55), s.bands[4], (x + y) % 17 < 3 ? 0.34 : (x + y) % 17 === 4 ? 0.2 : 0.04)
    const warm = mix(rgb(0xffe2a6), rgb(0xd2955a), Math.min(1, Math.max(0, (y - 3) / 23 + (dither(x, y) - 0.5) * 0.35)))
    const shelf = y > 12 ? (y - 13) % 6 : -1, book = shelf === 5 ? 1 : shelf > 0 + (noise(x >> 1, y > 18 ? 2 : 1) > 0.5 ? 1 : 0) && noise(x >> 1, y > 18 ? 4 : 3) > 0.28 ? 1 : 0
    return mix(day, book ? mix(warm, [92, 58, 66], 0.62) : warm, on)
  }, repeat)
}

/** A halo in steps, for a lamp: it is added to what is behind, so that black is nothing. */
export const glow = () => paint(32, 32, (x, y) => {
  const d = Math.hypot(x - 15.5, y - 15.5) / 15.5, k = Math.max(0, Math.min(4, Math.floor((1 - d) * 4 + dither(x, y)))) / 4
  return [255 * k * k, 205 * k * k, 128 * k * k]
})

/** What is seen from a window with this air: the same sky as outside, hills, the garden and a tower of the library. */
export const outlook = (air: Air) => {
  const s = skyAt(air), white = whiteness(air), lit = 1 - s.night * 0.72, rain = air.weather === 'rain', veil = { clear: 0.12, cloudy: 0.2, rain: 0.42, snow: 0.42, fog: 0.74 }[air.weather]
  const shaded = (c: Rgb, far: number): Rgb => mix(mix(mix([14, 24, 44], c, lit), s.bands[2], 0.1 + (1 - lit) * 0.12), s.bands[4], veil * far)
  const lawn = LAWN[air.season].map(rgb), leaf = { spring: [0xc79bb4, 0xe6c6d4], summer: [0x4b6f4c, 0x688f60], autumn: [0xa9643f, 0xcf934f], winter: [0x776b6e, 0x988d8e] }[air.season].map(rgb)
  const cloud = mix(s.bands[4], s.night > 0.5 ? s.bands[2] : [250, 250, 247], s.night > 0.5 ? 0.4 : rain ? 0.12 : 0.6), cover = { clear: 0.7, cloudy: 0.46, rain: 0.4, snow: 0.5, fog: 2 }[air.weather]
  const trees = [[6, 34, 4.4], [47, 35, 5], [36, 37, 3], [15, 38, 2.6]]
  return paint(56, 50, (x, y) => {
    if (rain) { const lane = x + (y >> 1), from = y + Math.floor(noise(lane, 7) * 30); if (from % 13 < 4 && noise(lane, 90 + Math.floor(from / 13)) > 0.78) return mix(s.bands[4], [214, 230, 239], 0.45) }      // short slanted lines
    if (air.weather === 'snow' && noise(x, y + 300) > 0.975) return mix(s.bands[4], [255, 255, 255], 0.85)
    const near = 42 + Math.round(1.6 * Math.sin(x / 8 + 2)), hill = 34 + Math.round(3 * Math.sin(x / 9) + 1.3 * Math.sin(x / 3.1)), ridge = 29 + Math.round(3.4 * Math.sin(x / 12 + 4) + 1.2 * Math.sin(x / 4))
    for (const [a, b, r] of trees) {
      const d = Math.hypot(x - a, (y - b) * 1.05) + (noise(x, y) - 0.5) * 1.3
      if (d < r && !(air.season === 'winter' && noise(x, y + 9) > 0.45)) return shaded(white > 0.3 && y < b - r * 0.35 ? SNOW[2] : leaf[x - a + (y - b) < -r * 0.3 ? 1 : 0], 0.35)
      if (Math.abs(x - a) < 1 && y > b && y <= near) return shaded([84, 70, 78], 0.35)
    }
    if (y > near) return shaded(snowed(lawn[y - near < 2 ? 2 : noise(x >> 1, y) > 0.6 ? 1 : 0], x, y, 56, white), 0.1)
    if (x > 21 && x < 30 && y > 21 + (Math.abs(x - 25) >> 1) && y <= near) {                                  // the tower
      if (y < 26) return shaded(white > 0.3 ? SNOW[1] : [96, 116, 134], 0.45)
      if ((y === 29 || y === 30 || y === 34 || y === 35) && (x === 24 || x === 26)) return mix(shaded([92, 116, 130], 0.4), [255, 214, 142], s.lamps)
      return shaded(plus([206, 199, 186], x > 26 ? -26 : 0), 0.45)
    }
    if (y > hill) return shaded(snowed(mix(lawn[1], [104, 140, 128], 0.5), x + 13, y, 56, white), 0.55)
    if (y > ridge) return shaded(mix(mix(lawn[0], [116, 146, 160], 0.75), SNOW[1], white * 0.6), 0.8)
    const moon = Math.hypot(x - 41, y - 10)
    if (s.night > 0.5 && cover === 0.7 && moon < 4.3) return Math.hypot(x - 42.8, y - 8.8) < 3.5 ? mix(s.bands[1], [241, 234, 214], 0.18) : [241, 234, 214]
    const body = spots(x, y * 2.4 % 56, 56, 3, 25) * 0.65 + spots(x, y * 2.4 % 56, 56, 7, 14) * 0.35
    if (body > cover + (dither(x, y) - 0.5) * 0.06 && y > 2) return body > cover + 0.08 ? cloud : mix(cloud, s.bands[3], 0.5)
    if (s.night > 0.5 && cover === 0.7 && y < 22 && noise(x, y) > 0.985) return [223, 231, 234]
    const t = Math.min(3.999, y / 36 * 4), k = Math.floor(t)
    return s.bands[t - k > dither(x, y) ? k + 1 : k]
  })
}
