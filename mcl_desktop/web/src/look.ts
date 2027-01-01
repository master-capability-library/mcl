// The body of a book: decoration that is always the same for the same record. Height and width say nothing about it; only the colour does.

export interface Look { width: number; height: number; band: number }     // 0..1 each, 0..2 for band

export function lookOf(id: string): Look {
  let n = 0x811c9dc5
  for (let i = 0; i < id.length; i++) n = Math.imul(n ^ id.charCodeAt(i), 0x01000193) >>> 0
  return { width: (n & 0xff) / 255, height: ((n >>> 8) & 0xff) / 255, band: ((n >>> 16) & 0xff) % 3 }
}
