// The colours of the air: what the sky and the light look like for a season, a weather and an hour. Pure arithmetic, without Three.js.
// Owner: art. The scene (ambient.ts) and the window of the room (pixels.ts) read the same table, so that inside and outside are the same day.
import type { Air, Season, Weather } from './ambient.js'

export type Rgb = [number, number, number]                      // 0..255, sRGB
export interface Sky {
  bands: Rgb[]                                                  // five colours, from the highest point to the horizon
  key: Rgb; power: number                                       // the sun or, at night, the moon
  above: Rgb; below: Rgb; fill: number                          // what the sky and the ground give back
  toward: Rgb                                                   // where the key light comes from, as a direction
  night: number; lamps: number                                  // 0..1
}
const hex = (n: number): Rgb => [n >> 16 & 255, n >> 8 & 255, n & 255]
export const mix = (a: Rgb, b: Rgb, k: number): Rgb => [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k]
const light = (c: Rgb) => c[0] * 0.3 + c[1] * 0.59 + c[2] * 0.11
const same = (n: number): Rgb => [n, n, n]

/** hour, five bands, key, its power, sky, ground, fill, night, lamps. Between two rows everything is mixed. */
type Row = [number, number, number, number, number, number, number, number, number, number, number, number, number]
const DAY: Row[] = [
  [0,    0x101a35, 0x172643, 0x203555, 0x2d4768, 0x40597b, 0xaebfe8, 1.15, 0x8398c6, 0x4a5064, 1.5, 1, 1],
  [4.8,  0x142040, 0x1e2f50, 0x2e4263, 0x4b5a7c, 0x74718f, 0xa7b4de, 1.0, 0x8a98c2, 0x54566a, 1.45, 0.9, 1],
  [6,    0x3f5f8c, 0x6a80a6, 0xa394b1, 0xd9aaa9, 0xf0c7a4, 0xffb185, 1.45, 0xb4b8d6, 0x7f787c, 1.35, 0.2, 0.7],
  [7.2,  0x6490b6, 0x93adc6, 0xc6bccb, 0xebcaba, 0xf6dfc0, 0xffcf9f, 1.95, 0xccd3e4, 0x8f8984, 1.35, 0, 0.35],
  [9.5,  0x6fa6c8, 0x8bbad4, 0xa9cedf, 0xc7dee3, 0xe2ebe2, 0xffefd0, 2.35, 0xdde8f0, 0x9a958a, 1.4, 0, 0],
  [13,   0x5f9cc4, 0x7db0d1, 0x9cc5dc, 0xbdd9e3, 0xdce8e3, 0xfff7e4, 2.5, 0xe4eef4, 0x9c978c, 1.45, 0, 0],
  [16,   0x6a98bd, 0x8fb2ca, 0xb5c6cc, 0xdad3c0, 0xeed9b4, 0xffe3b0, 2.35, 0xdfe1e4, 0x99908a, 1.35, 0, 0],
  [17.8, 0x47628e, 0x74799f, 0xad8aa3, 0xdea08c, 0xf3c48f, 0xffab6b, 2.05, 0xb9b3cf, 0x82737a, 1.25, 0.1, 0.7],
  [19.3, 0x27395f, 0x3c4b75, 0x61608a, 0x8f7193, 0xbd8f90, 0xb7a6d2, 0.95, 0x9292bd, 0x58526a, 1.35, 0.55, 1],
  [20.8, 0x121d3a, 0x1a2a49, 0x25395a, 0x36506f, 0x4d6283, 0xaebfe8, 1.1, 0x8699c6, 0x4b5166, 1.5, 0.95, 1],
  [24,   0x101a35, 0x172643, 0x203555, 0x2d4768, 0x40597b, 0xaebfe8, 1.15, 0x8398c6, 0x4a5064, 1.5, 1, 1],
]
/** Rise and set of the sun, not far from 6 and 18: a chosen hour has to look like that hour in every season. */
const SUN: Record<Season, [number, number]> = { spring: [6, 18.2], summer: [5.7, 18.6], autumn: [6.2, 18], winter: [6.5, 17.7] }
const TINT: Record<Season, Rgb> = { spring: [255, 253, 246], summer: [255, 250, 236], autumn: [255, 240, 220], winter: [240, 247, 255] }
/** How grey the sky gets, how much of it is left, and what is left of the key and of the fill. */
const VEIL: Record<Weather, { grey: number; pale: number; bright: number; key: number; fill: number; flat: number; lamps: number }> = {
  clear: { grey: 0, pale: 0, bright: 1, key: 1, fill: 1, flat: 0, lamps: 0 },
  cloudy: { grey: 0.62, pale: 0.06, bright: 0.96, key: 0.42, fill: 1.28, flat: 0.35, lamps: 0.15 },
  rain: { grey: 0.72, pale: 0, bright: 0.74, key: 0.26, fill: 1.16, flat: 0.45, lamps: 0.45 },
  snow: { grey: 0.7, pale: 0.22, bright: 1, key: 0.42, fill: 1.36, flat: 0.5, lamps: 0.25 },
  fog: { grey: 0.74, pale: 0.24, bright: 0.97, key: 0.3, fill: 1.36, flat: 0.8, lamps: 0.45 },
}

export function skyAt(air: Air): Sky {
  const [rise, set] = SUN[air.season], h = (air.hour % 24 + 24) % 24
  const solar = h < rise ? h / rise * 6 : h > set ? 18 + (h - set) / (24 - set) * 6 : 6 + (h - rise) / (set - rise) * 12
  const n = Math.max(1, DAY.findIndex(r => r[0] >= solar)), a = DAY[n - 1], b = DAY[n], k = (solar - a[0]) / (b[0] - a[0])
  const color = (i: number) => mix(hex(a[i]), hex(b[i]), k), much = (i: number) => a[i] + (b[i] - a[i]) * k
  const v = VEIL[air.weather], night = much(11), dark = air.theme === 'dark'
  let bands = [1, 2, 3, 4, 5].map(color)
  const middle = bands[3]
  bands = bands.map(c => {
    const flat = mix(c, middle, v.flat), g = light(flat), grey = mix(flat, [g * 0.92, g * 1.0, g * 1.09], v.grey * (1 - night * 0.45))
    const out = mix(grey, [226, 232, 234], v.pale * (1 - night * 0.55)).map(x => x * (v.bright + (1 - v.bright) * night * 0.5)) as Rgb
    return dark ? mix(out, [24, 38, 46], (1 - night) * 0.13) : mix(out, [176, 196, 210], night * 0.3)     // it must not shout beside the interface
  })
  // the sun goes from the right to the left of the viewer; the moon stays high on the left
  const turn = (solar - 6) / 12 * Math.PI, up = solar > 5.4 && solar < 19
  const toward: Rgb = up ? [Math.cos(turn) * 0.95, 0.42 + Math.sin(turn) * (air.season === 'winter' ? 0.7 : 0.95), 0.62] : [-0.55, 1, 0.5]
  const key = mix(color(6), mix(color(6), TINT[air.season], 0.4).map((x, i) => x * TINT[air.season][i] / 255) as Rgb, 1 - night), g = light(key)
  return {
    bands, toward, night, key: mix(key, same(g), v.grey * 0.7), power: much(7) * v.key,
    above: mix(color(8), same(light(color(8)) * 1.02), v.grey * 0.6), below: air.weather === 'snow' || air.season === 'winter' ? mix(color(9), color(8), 0.45) : color(9),
    fill: much(10) * (1 + (v.fill - 1) * (1 - night * 0.6)) * (dark ? 1 : 1 + night * 0.18), lamps: Math.min(1, much(12) + v.lamps),
  }
}

/** Is the ground white? In winter there is always some snow left; while it snows, in any season. */
export const whiteness = (air: Air) => air.weather === 'snow' ? 1 : air.season === 'winter' ? 0.45 : 0
