// Help, for somebody who opens MCL for the first time. shell.go({ view: 'help', tab: 'palabras' }) opens it in one part. Owner: shell.
import { ask, BridgeError } from '../bridge.js'
import { button, h, type Child } from '../dom.js'
import type { Page, Route, Shell, View } from '../page.js'
import type { Status } from '../types.js'
import { facts, head, page, quiet, state } from '../ui.js'
import { trouble } from '../words.js'

const keys = (...names: string[]) => h('span', { class: 'keys' }, ...names.map(n => h('kbd', {}, n)))
const p = (...text: Child[]) => h('p', {}, ...text)

export function open(shell: Shell, route: Route): Page {
  const go = (view: View, text: string) => button(text, () => shell.go({ view }), { class: 'link' })
  const service = h('p', { role: 'status' }, 'Preguntando si todo responde…')
  const PARTS: [string, string, Child[]][] = [
    ['que-es', 'Qué es MCL', [
      p('Una biblioteca de capacidades para agentes de inteligencia artificial: instrucciones escritas, llamadas también skills, que un agente puede seguir. Sirve para encontrarlas, compararlas y decidir cuáles quieres en cada proyecto.'),
      h('h3', {}, 'Qué no hace'),
      h('ul', { class: 'dots' }, h('li', {}, 'No dice que una capacidad sea segura ni buena. Que esté aquí solo significa que alguien la registró.'),
        h('li', {}, 'No ejecuta capacidades ni obedece lo que dicen. Su texto se muestra como texto.'), h('li', {}, 'No se conecta a internet ni te pide una cuenta.')),
      p('MCL puede equivocarse. Revisa una capacidad antes de usarla.'),
      p('Lo que ves ahora es una biblioteca inventada para probar la ventana. No es tu catálogo.')]],
    ['empezar', 'Por dónde empezar', [
      h('ol', {}, h('li', {}, go('explore', 'Busca en Explorar'), ' una palabra de lo que necesitas, como «citas».'), h('li', {}, 'Abre una ficha y lee de dónde viene, qué versión es y qué no se sabe de ella.'),
        h('li', {}, 'Si te interesa, añádela a un proyecto. Queda como candidata: todavía no decides nada.'), h('li', {}, 'Compara y decide en ', go('projects', 'Proyectos'), '.'))]],
    ['campus', 'Cómo leer el campus', [
      p('Es la misma biblioteca en cuatro escalas. En todas, la lista de al lado dice lo mismo que el dibujo y abre las mismas fichas.'),
      facts([['Casa', 'Cada libro del librero es un registro.'], ['Biblioteca', 'Cada librero con cartela es una colección. Sus lomos no son registros.'], ['Gran biblioteca', 'Igual que la Biblioteca, con más sitio.'],
        ['Campus', 'Cada puesto es una colección, y cada edificio lleva a su escala.']]),
      p('La estación, el clima, la hora, los muebles y los personajes son decorativos, con una excepción: el archivero que llega caminando.'),
      h('h3', {}, 'Los agentes que consultan'),
      p('Un agente puede preguntar a la biblioteca con MCP, una forma común de conectar programas. Si activas la actividad al configurarlo, el campus muestra sus consultas mientras lo miras: el archivero llega y habla con la bibliotecaria, y cuando MCL responde, los libros que recibió salen del estante. Si abre un registro exacto, va hasta ese libro. Fuera de la Casa va hasta su colección. En la Casa caben dos a la vez y en las otras escalas, tres; a los demás solo los cuenta el texto de al lado.'),
      p('Cada movimiento corresponde a una consulta real: cuando llega y cuando MCL la responde. Si la respuesta no llega hasta aquí, el agente se va sin libros y el texto lo dice.'),
      p('Cada conexión cuenta como un agente distinto, aunque sea el mismo programa. El nombre lo declara el programa y MCL no lo comprueba: aquí no hay identidades verificadas. Si no da ninguno, el texto dice que no se sabe quién es.'),
      p('MCL recibe el tipo de consulta, los registros de la respuesta y ese nombre. No recibe lo que el agente escribió y no guarda nada. Se apaga con «Ver agentes».')]],
    ['palabras', 'Qué significa cada palabra', [
      p('Son cosas distintas. Ninguna lleva a la siguiente por sí sola.'),
      facts([['Candidata', 'Está en un proyecto para pensarla.'], ['Seleccionada', 'La elegiste entre las candidatas. No da permiso para nada.'],
        ['Autorizada', 'Alguien dio permiso para instalar esa versión exacta. Por ahora MCL no puede dar ese permiso.'], ['Instalada', 'En una fecha se comprobó que la copia que hiciste tú era igual al plan. MCL no instala nada, y esto no dice que funcione.'],
        ['Evaluada', 'Alguien probó esa versión exacta y registró el resultado, bueno o malo.'], ['Sin revisar', 'La biblioteca no tiene ninguna revisión de su seguridad. No es buena ni mala señal.'],
        ['Con revisión declarada', 'Una persona o un agente dijo qué miró en esa versión exacta. No cambia su estado en el catálogo.'],
        ['Declarada', 'Lo dice su autor, como la versión o la licencia. MCL lo repite y no lo comprueba.'], ['Huella', 'Un número que cambia si cambia un solo byte. Dice si dos cosas son idénticas, no si son seguras.']])]],
    ['teclado', 'Con el teclado', [
      h('dl', { class: 'facts' }, ...([[keys('Ctrl', 'K'), 'Ir al buscador'], [keys('Alt', '1'), 'Abrir Inicio. Con 2, Campus; 3, Explorar; 4, Proyectos; 5, Evidencia, y 6, Comunidad'],
        [keys('Tab'), 'Pasar al control siguiente. Con Mayús, al anterior'], [keys('Flechas'), 'Pasar de un libro a otro, o de una pestaña a otra'], [keys('Entrar'), 'Abrir la ficha del libro elegido'],
        [keys('Esc'), 'Cancelar una pregunta, cerrar el menú, salir del buscador o volver desde una ficha']] as [Child, string][]).flatMap(([k, what]) => [h('dt', {}, k), h('dd', {}, what)])),
      p('Para ver todo más grande o más chico, usa Ctrl con + o −, o gira la rueda del ratón con Ctrl presionada.')]],
    ['datos', 'Qué se guarda y dónde', [
      p('La biblioteca inventada y todo lo que hagas aquí están en una carpeta temporal de este equipo. Al cerrar la ventana se borra. Los ajustes tampoco se guardan.'),
      p('Si MCL se cierra de golpe, esa carpeta se queda hasta que vuelvas a abrir MCL, que la borra. Está en la carpeta temporal de Windows y su nombre empieza por ', h('code', {}, 'mcl-desktop-'), '.'),
      p('Los archivos de trabajo de la ventana van aparte. MCL los retira la próxima vez que se abre.')]],
    ['fallos', 'Si algo falla', [
      facts([['MCL dejó de responder', 'Pulsa Reintentar. Empieza otra vez con la biblioteca inventada, sin los cambios que hayas hecho en esta ventana.'],
        ['La sala 3D no se abre', h('span', {}, 'La lista y las fichas funcionan sin ella. Prueba con la baja carga en ', go('settings', 'Ajustes'), '.')],
        ['La búsqueda no encuentra', 'Prueba con una sola palabra. Compara palabras exactas y no entiende sinónimos.'], ['Nada responde', 'Cierra la ventana y ábrela otra vez.']]),
      p('Un error trae un código en mayúsculas. Cópialo si pides ayuda a alguien.'), service]],
    ['licencias', 'Licencias', [
      p('La sala 3D usa Three.js 0.187.0, con licencia MIT. Copyright 2010-2026, autores de three.js.'), p('La ventana usa Tauri y otros componentes de Rust. Sus licencias están en el aviso que acompaña al paquete.'),
      p('Cada capacidad conserva la licencia que declara su autor. MCL no la comprueba.')]],
  ]
  const names = new Map<string, HTMLElement>()
  const parts = PARTS.map(([id, name, body]) => { const t = h('h2', { tabindex: '-1' }, name); names.set(id, t); return h('section', {}, t, ...body) })
  const show = (id: string) => { const t = names.get(id)!; t.scrollIntoView({ block: 'start', behavior: shell.calm ? 'auto' : 'smooth' }); t.focus({ preventScroll: true }) }
  ask<Status>('desk.status').then(d => service.replaceChildren(d.unavailable?.length ? state('MCL responde solo en parte', 'warn') : state('MCL responde', 'good'),
    h('span', { class: 'quiet' }, '. Contrato ', h('code', {}, d.core_contract), d.python ? `, Python ${d.python}` : '', '.')),
    e => service.replaceChildren(state(trouble(e instanceof BridgeError ? e.code : 'INTERNAL'), 'bad')))
  const start = names.get(route.tab ?? '')
  return { title: 'Ayuda', focus: start, shown: () => start?.scrollIntoView({ block: 'start' }),
    node: page('help', head('Ayuda'), h('div', { class: 'split' }, h('nav', { 'aria-label': 'En esta página' }, quiet('En esta página'), ...PARTS.map(([id, name]) => button(name, () => show(id), { class: 'link' }))), h('div', { class: 'text' }, ...parts))) }
}
