// Settings of this window. Owner: shell.
import { h } from '../dom.js'
import type { Look, Page, Route, Shell } from '../page.js'
import { head, page } from '../ui.js'

/** A window in small, in the colours of a theme. It is a drawing: the word beside it says the same. */
const small = (theme: string) => h('span', { class: 'mini', 'data-theme': theme }, h('i'), h('span', { class: 'case' }, ...['0', '0', '1', '1', '2'].map(slot => h('b', { 'data-slot': slot }))))
const LOOKS: [Look, string, string[]][] = [['dark', 'Oscuro', ['dark']], ['light', 'Claro', ['light']], ['system', 'Como el sistema', ['dark', 'light']]]

export function open(shell: Shell, _route: Route): Page {
  const pick = (name: string, value: string, now: boolean, set: () => void) => {
    const i = h('input', { type: 'radio', name, value })
    i.checked = now
    i.addEventListener('change', set)
    return i
  }
  const looks = LOOKS.map(([look, text, themes]) => ({ look, text, themes, input: pick('theme', look, shell.look() === look, () => shell.setLook(look)) }))
  const calm = h('input', { type: 'checkbox', name: 'calm' }), asked = matchMedia('(prefers-reduced-motion: reduce)').matches
  calm.checked = shell.calm
  calm.disabled = asked
  calm.addEventListener('change', () => shell.setCalm(calm.checked))
  const group = (id: string, name: string, more: string, ...options: HTMLElement[]) => h('fieldset', { 'aria-describedby': id }, h('legend', {}, name), h('p', { class: 'quiet', id }, more), h('div', { class: 'options' }, ...options))
  return { title: 'Ajustes',
    themed() { for (const l of looks) l.input.checked = l.look === shell.look() },      // the button of the bar changes it too
    node: page('settings', head('Ajustes', 'Duran hasta que cierres la ventana.'),
      group('about-theme', 'Tema', 'Los colores de toda la ventana. «Como el sistema» sigue lo que eliges en Windows.',
        ...looks.map(l => h('label', { class: 'look' }, h('span', { class: 'pair', 'aria-hidden': 'true' }, ...l.themes.map(small)), l.input, l.text))),
      group('about-low', 'Sala 3D', 'La baja carga quita las sombras y pide menos al equipo. Úsala si la sala va lenta.',
        h('label', {}, pick('low', 'normal', !shell.low, () => shell.setLow(false)), 'Normal'), h('label', {}, pick('low', 'low', shell.low, () => shell.setLow(true)), 'Baja carga')),
      group('about-calm', 'Movimiento', asked ? 'Windows ya pide menos movimiento, y MCL lo respeta.' : 'Quita las transiciones: lo que cambia, cambia de una vez.', h('label', {}, calm, 'Reducir el movimiento'))) }
}
