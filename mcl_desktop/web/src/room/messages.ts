// What crosses between the interface and the room. The room gets numbers and choices of closed lists: no name, identifier or text of the library reaches it.
import type { Season, Weather } from './ambient.js'

export interface RoomBook { slot: number | null; width: number; height: number; band: number }
export type Theme = 'dark' | 'light'
export type Scale = 'house' | 'library' | 'great' | 'campus'
export type View = 'iso' | 'top' | 'walk'
/** What the person chose. `still` is what the system asks for: less movement. */
export interface Choice { scale: Scale; view: View; season: Season; weather: Weather; hour: number; paused: boolean; low: boolean; still: boolean; theme: Theme }
export type Kind = 'book' | 'group' | 'door'                     // a book by its index; a collection by its colour, 3 for the others; a building by its place in SCALES
export const SCALES: Scale[] = ['house', 'library', 'great', 'campus']

/** The outline, on the screen, of something that a name should not cover: what can be chosen, or, with `kind` null, a window of colours, a clock, a skylight or a door. 0..1, corner by corner. */
export interface Shape { kind: Kind | null; index: number; line: [number, number][] }

/** One notice of a real agent, as the room needs it: `who` is a number that this window gave. `ask` and `look` are questions, to find something and about one record, and have
    no books; `desk` and `book` are their answers: what the librarian found, and one record that was opened. */
export interface Asked { who: number; did: 'ask' | 'look' | 'desk' | 'book' | 'left'; books: number[]; slots: number[] }

export type ToRoom =
  | { type: 'start'; canvas: OffscreenCanvas; width: number; height: number; ratio: number; choice: Choice; books: RoomBook[] }
  | { type: 'size'; width: number; height: number; ratio: number }
  | { type: 'choose'; change: Partial<Choice> }
  | { type: 'pointer'; x: number; y: number; click: boolean }     // -1..1; outside of that range when the pointer left
  | { type: 'select'; index: number }
  | { type: 'group'; index: number }
  | { type: 'point'; kind: Kind; index: number }                 // the pointer or the keyboard is on the name of something: the room says which one it is
  | { type: 'move'; x: number; y: number }                       // points of the screen: the picture follows the hand; on foot, the head turns
  | { type: 'zoom'; by: number; x: number; y: number }           // more than 1 is nearer; on foot, steps ahead
  | { type: 'stop'; next: boolean }                              // the next stop of the walk, or the first picture again
  | { type: 'visible'; on: boolean }
  | { type: 'visit'; asked: Asked }
  | { type: 'alone' }                                            // the person does not want to see the agents any more
  | { type: 'ping'; n: number }
export type FromRoom =
  | { type: 'ready'; scale: Scale; shown: number }
  | { type: 'picked'; kind: Kind; index: number }
  | { type: 'hover'; kind: Kind; index: number }                  // index -1: nothing
  | { type: 'marks'; at: { kind: Kind; index: number; x: number; y: number; hangs: boolean }[]; shapes: Shape[] }      // where the names go, 0..1 from the corner above on the left: each one stands on its point, or hangs from it
  | { type: 'failed'; reason: 'NO_WEBGL' | 'CONTEXT_LOST' | 'INTERNAL' }
  | { type: 'pong'; n: number; frames: number; calls: number; triangles: number; guests: number; lit: number; opened: number }
