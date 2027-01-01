// What the codes of mcl_trust, mcl_recommend and mcl_evaluation mean for a person. Owner: evidence.
// A test compares these lists with the ones of those packages. A code that is not here is shown as it is: it is never guessed.
import { h, type Child } from '../dom.js'
import type { Book } from '../types.js'
import type { Tone } from '../ui.js'
import { declared } from '../words.js'

export type Outcome = 'for' | 'same' | 'unclear' | 'against' | 'missing'
export const POINT: Record<string, string> = {
  maintainer: 'Quién la mantiene', license: 'Licencia', instructions: 'Instrucciones', scripts: 'Guiones que se ejecutan', binaries: 'Archivos binarios', references: 'Referencias a otros archivos',
  dependencies: 'Lo que necesita instalado', network: 'Uso de la red', secrets: 'Claves y secretos', file_access: 'Acceso a archivos', permissions: 'Permisos que pide',
  destructive_operations: 'Órdenes que borran', prompt_injection: 'Órdenes escondidas para el agente',
}
export const STATE: Record<string, [string, Tone]> = {
  FINDING: ['Con hallazgo', 'bad'], NO_FINDING_IN_SCOPE: ['Sin hallazgos en lo que se miró', 'plain'], UNKNOWN: ['Se miró y no se pudo saber', 'warn'], NOT_CHECKED: ['Nadie lo ha mirado', 'plain'],
}
export const SIGNAL: Record<string, string> = {
  'static:scripts_present': 'trae guiones', 'static:shell_pipe_to_interpreter': 'ejecuta algo que descarga', 'static:encoded_command': 'tiene una orden codificada', 'static:destructive_command': 'tiene una orden que borra',
  'static:binaries_present': 'trae binarios', 'static:archives_present_not_extracted': 'trae archivos comprimidos que no se abrieron', 'static:network_url': 'menciona una dirección de red',
  'static:credentials_mentioned': 'habla de claves', 'static:hooks_mentioned': 'habla de ganchos que se ejecutan solos', 'static:allowed_tools_declared': 'declara herramientas permitidas',
  'static:link_in_package_not_followed': 'trae un enlace a otro archivo que no se siguió', 'static:prompt_injection_phrase': 'tiene una frase que intenta dar órdenes', 'static:hidden_unicode': 'tiene letras invisibles',
  'text:instruction_override': 'su descripción intenta dar órdenes', 'text:system_prompt_reference': 'su descripción habla del mensaje de sistema', 'text:role_markup': 'su descripción imita los mensajes de un agente',
  'text:pipe_to_shell': 'su descripción ejecuta algo que descarga', 'text:destructive_command': 'su descripción tiene una orden que borra', 'text:secret_request': 'su descripción habla de claves',
  'text:hidden_unicode': 'su descripción tiene letras invisibles', 'text:control_characters': 'su descripción tiene signos de control',
}
export const BECAUSE: Record<string, string> = {
  NOTHING_FOUND: 'Ninguna capacidad de la biblioteca contiene esas palabras.', ALL_LEFT_OUT: 'Todas las que se encontraron quedaron fuera.', ONLY_EVIDENCE_AGAINST: 'Lo único que se sabe de las que coinciden está en su contra.',
  SEVERAL_TIED: 'Nada de lo que MCL sabe dice cuál es mejor.', NOT_ALL_THE_WORDS: 'No están todas las palabras de lo que pediste.', EVIDENCE_FOR_THIS_VERSION: 'Hay evidencia a favor de esta versión exacta.',
  MIXED_EVIDENCE: 'Hay evidencia a favor y en contra de esta versión.', NO_EVIDENCE_THAT_IT_WORKS: 'Solo coinciden las palabras: no hay evidencia de que funcione.', EVIDENCE_AGAINST: 'Hay evidencia en contra de esta versión.',
}
export const CONSTRAINT: Record<string, string> = {
  TEXT_SIGNALS: 'Su texto intenta dar órdenes a quien lo lee.', LICENSE_DECLARED: 'Pediste licencia declarada y no la tiene.', NO_RISK_SIGNALS: 'Pediste que no tuviera señales de riesgo y tiene.',
  REQUIRES_REVIEW: 'Pediste una revisión de esta versión exacta', REQUIRES_EXPERIMENT: 'Pediste un experimento a favor de esta versión exacta',
}
export const HAD: Record<string, string> = {
  NONE: 'no hay ninguno', OTHER_VERSION: 'el registro que hay es de otra versión', VERSION_UNKNOWN: 'del registro que hay no se sabe si es de esta versión', NOT_REAL_DATA: 'el que hay usa datos inventados',
  INCOMPLETE: 'al que hay le faltan números', NOT_IN_FAVOUR: 'el que hay no está a favor', NOTHING_LOOKED_AT: 'la revisión que hay no miró ningún punto', ONLY_DECLARED: 'lo que hay solo está declarado',
}
export const UNKNOWN: Record<string, string> = {
  SECURITY_NOT_CHECKED: 'Si es segura.', EFFICACY_NOT_CHECKED: 'Si sirve para lo que dice.', VERSION_NOT_IDENTIFIED: 'Qué contenido exacto tiene.', NO_REVIEW_OF_THIS_VERSION: 'Qué se encontraría al revisarla: nadie ha declarado una revisión.',
  REVIEW_LEFT_POINTS_UNCHECKED: 'Qué hay en los puntos que la revisión no miró.', MEASURE_NOT_COMPARED_WITH_THE_NEED: 'Si lo que midió el experimento es lo que necesitas.',
  EXPERIMENT_WITHOUT_REAL_DATA: 'Cómo le iría con datos reales: el experimento usó inventados.', EXPERIMENT_INCOMPLETE: 'Qué diría el experimento con todos sus números.', NO_EXPERIMENT_ON_THIS_VERSION: 'Cómo le iría en un experimento: no hay ninguno con esta versión.',
  NO_DEMONSTRATED_EXPERIENCE: 'Si a alguien le ha servido.', EXPERIENCE_NOT_CONSULTED: 'Qué dice la memoria de tus proyectos: aquí no se consulta.', EVIDENCE_OF_ANOTHER_VERSION_NOT_COUNTED: 'Si lo que se sabe de otra versión vale también para esta: no se contó.',
  EVIDENCE_OF_UNKNOWN_VERSION_NOT_COUNTED: 'De qué versión habla parte de la evidencia: no se contó.', OTHER_CONDITIONS_NOT_CHECKED: 'Si cumple la condición que escribiste.', DOMAIN_UNCLASSIFIED: 'A qué tema pertenece.',
  EVIDENCE_LEVEL_UNKNOWN: 'Qué evidencia declara su origen.', NO_LOCATION_UNDER_RULE: 'Cuál es su dirección original.', VERSION_NOT_PINNED: 'A qué commit corresponde la versión que declara.', VERSION_UNKNOWN: 'Qué versión declara.',
  PATH_EXISTENCE_NOT_CONFIRMED: 'Si su archivo original existe.', LICENSE_UNKNOWN: 'Qué licencia tiene.', LICENSE_NOASSERTION: 'Qué licencia tiene: su origen no afirma nada.', LICENSE_NOT_CHECKED: 'Si su licencia es la que dice.',
}
/** Why an experiment ended as it did. The numbers go apart. */
export const REASON: Record<string, string> = {
  WITHIN_MARGIN: 'Toda la diferencia posible cabe dentro del margen que se fijó antes de medir.', MARGIN_INSIDE_INTERVAL: 'El intervalo es tan ancho que caben una mejora y un empeoramiento.',
  DIRECTION_NOT_SHOWN: 'La media supera el margen, pero los casos no van casi todos hacia el mismo lado.', INCOMPLETE: 'Faltan mediciones del plan, así que MCL no da ningún número.',
  UNPLANNED_INVALID: 'Fallaron mediciones por una causa que el plan no preveía.', TOO_MANY_EXCLUDED: 'Quedaron fuera más casos de los que el plan permitía.', TOO_FEW_UNITS: 'Quedaron menos casos de los que pedía el plan.',
  EXCLUSIONS_CANNOT_BE_WEIGHED: 'No se puede saber cuánto pesan los casos que quedaron fuera.', EXCLUSIONS_COULD_CHANGE_IT: 'Los casos que quedaron fuera podrían cambiar el resultado.',
}
export const LIMIT: Record<string, string> = {
  OTHER_FIXTURES: 'Qué pasaría con otros casos.', RARE_CASES: 'Qué pasa con casos raros.', OTHER_CONDITIONS: 'Qué pasaría en otras condiciones.', OTHER_VERSIONS: 'Nada de otra versión.', VERSION_UNKNOWN: 'A qué versión exacta corresponde.',
  REAL_USE: 'Cómo va en uso real: los datos son inventados.', INDEPENDENT_JUDGEMENT: 'Un juicio independiente: los casos los escribió quien hizo lo que se mide.', NOT_CHECKED_BY_MCL: 'Que MCL lo haya medido: alguien trajo los valores.',
  NOT_PLANNED: 'Ninguna conclusión: la pregunta se escribió después de medir.',
}
export const FAILED: Record<string, string> = { TIMEOUT: 'se agotó el tiempo', NO_DATA: 'el dato no llegó' }
/** In the order of the ring: the amber of the second and the red of the last one are hard to tell apart, so they are never neighbours. */
export const OUTCOME: Record<Outcome, string> = { for: 'A favor', unclear: 'Sin conclusión', same: 'Sin diferencia', missing: 'Faltan datos', against: 'En contra' }
/** What the variant did next to the reference; and the same when this version was the reference. */
export const VERDICT: Record<string, [string, string]> = {
  BETTER: ['salió mejor que la referencia', 'la otra versión salió mejor'], WORSE: ['salió peor que la referencia', 'la otra versión salió peor'],
  NO_DIFFERENCE_SHOWN: ['no mostró diferencia', 'no se mostró diferencia'], INCONCLUSIVE: ['no permite concluir', 'no se pudo concluir'],
}
export const WHO: Record<string, string> = { user: 'una persona', agent: 'un agente' }

/** The name that its author wrote: isolated, so that its letters do not reorder the sentence around it. */
export const named = (b: Book | null): HTMLElement => h('bdi', {}, b ? b.untrusted.name || 'Sin nombre' : 'una versión que ya no está')
export const which = (b: Book) => `${declared(b.declared_ref) ?? 'sin versión'}, ${b.untrusted.collection ?? 'sin colección'}`
export const said = (o: Outcome): HTMLElement => h('span', { class: 'said', 'data-outcome': o }, OUTCOME[o])
export const list = (rows: Child[], name = 'dots') => h('ul', { class: name }, ...rows.map(r => h('li', {}, r)))
