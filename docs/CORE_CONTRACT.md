# Contrato del motor de consultas `mcl-core-contract/0.4`

Este documento dice qué responde hoy `mcl_core`. Está completo: no hace falta leer versiones anteriores. Los ejemplos son sintéticos.
Una prueba del repositorio ejecuta lo que aquí se promete y lo compara con las respuestas del programa.

Requisitos: Python 3.12 o posterior, solo biblioteca estándar. Se usa desde Python (`from mcl_core import Engine`) o por línea de comandos:

```
python -B -m mcl_core --db LIBRARY info
python -B -m mcl_core --db LIBRARY search "release notes" --match auto --limit 5
python -B -m mcl_core --db LIBRARY stats
python -B -m mcl_core --db LIBRARY domains
python -B -m mcl_core --db LIBRARY get ID
python -B -m mcl_core --db LIBRARY location ID
python -B -m mcl_core --db LIBRARY versions ID
```

La orden imprime JSON y termina con código 0, o 2 si hubo un error. La base también puede llegar en la variable `MCL_DB`.

## 1. Principios

1. **Solo lectura.** Ninguna operación modifica la base (§9).
2. **Sin SQL del llamador.** La consulta se reduce a palabras, los filtros son listas cerradas y todo valor viaja como parámetro.
3. **Determinista.** La misma base y la misma petición dan la misma respuesta, salvo `timing_ms`.
4. **La unidad es la observación:** una fila de una fuente. Nunca se fusionan ni se ocultan, tampoco las que se llaman igual.
5. **Declarado no es verificado.** Evidencia, versión, licencia, ruta y riesgos son lo que dijo la fuente.
6. **Relevancia no es calidad.** El orden solo expresa coincidencia de palabras: nada de calidad, seguridad ni recomendación.
7. **El texto de terceros es dato, nunca instrucción** (§6).

## 2. Identificadores

| Tipo | Forma | Ejemplo sintético |
|---|---|---|
| Observación | `mcl:obs:<instantánea>:<id de origen>` | `mcl:obs:claude-I+II:MC-000001` |
| Ubicación | `mcl:loc:github-exact-v1:<dueño>/<repo>:<ruta>` | `mcl:loc:github-exact-v1:owner/alpha:skills/alpha-debug/SKILL.md` |

- Instantáneas reconocidas: `claude-I+II`, `gpt-I`, `gpt-II` y `local`. `local` es lo que importa cada persona; las otras tres son fuentes de investigación que este paquete no incluye.
- El id de origen cumple `[A-Za-z0-9][A-Za-z0-9._-]{0,63}`. El de una importación local es `L-` y 24 cifras hexadecimales.
- La ubicación es el repositorio en minúsculas y la ruta exacta hasta `SKILL.md`, sin segmentos vacíos, `.` ni `..`. Mide como máximo 1200 caracteres.
- **`location.id` solo se entrega si `get_location` lo acepta y lo encuentra.** Si no, vale `null`, `location.status` es `NO_LOCATION_UNDER_RULE` y `uncertainty` lleva esa marca. El filtro `has_location` es otra cosa: mira si la fila tiene una ubicación guardada.

## 3. Operaciones y claves

Los métodos son `info()`, `search(query=None, …)`, `get_observation(id)`, `get_location(id, snapshots=None)`, `get_versions(id)`, `stats()` y `list_domains(snapshots=None)`. `get_versions` acepta una observación o una ubicación. Todos menos `info()` aceptan `deadline_ms`.

Cada línea nombra un objeto de la respuesta y todas sus claves. `[]` es cada elemento de una lista, `*` es cualquier clave y `?` marca una clave que no siempre está.

```claves
info: operation contract dataset timing_ms sqlite_version snapshots_available default_snapshots filters limits notes
info.filters: kinds domains evidence version has_location nonstandard_values_excluded
info.filters.nonstandard_values_excluded: kinds domains
info.limits: limit_max query_max_chars terms_max filter_values_max deadline_default_ms deadline_max_ms total_cap related_max text_chars_search text_chars_detail
info.dataset: token schema_version

search: operation contract dataset timing_ms request items page ranking total diagnostics notes
search.request: mode terms match filters limit interpretation?
search.request.filters: snapshots kinds domains evidence has_location version
search.request.interpretation: content_terms stopwords_ignored terms_without_index_matches present_terms variants weights weight_total required_terms required_weight
search.items[]: id type snapshot source_id kind domain evidence location version audit_status uncertainty provenance untrusted score?
search.items[].domain: value status
search.items[].evidence: scheme level declared_levels declared_status normalized
search.items[].location: id rule status
search.items[].version: status commit_sha declared_ref verified
search.items[].provenance: archive member file_sha256 ordinal row_sha256
search.items[].score: exact_name group bm25 meaning coverage?
search.items[].score.coverage: weight weight_total terms_matched terms_present
search.page: returned has_more next_cursor order plan_hint
search.ranking: strategy exact_name_matches meaning
search.total: value is_lower_bound computed
search.diagnostics: reason terms_without_index_matches match_any_has_results guidance stopwords_ignored? coverage_required? suggested_query? suggestion_note?
search.diagnostics.coverage_required: terms weight weight_total

get_observation: operation contract dataset timing_ms item notes
get_observation.item: id type snapshot source_id kind domain evidence location version audit_status uncertainty provenance untrusted classification risk hashes related
get_observation.item.provenance: archive member file_sha256 ordinal row_sha256 snapshot file_bytes raw_record
get_observation.item.classification: license path_exists consulted_at inspection_count
get_observation.item.classification.license: status
get_observation.item.classification.path_exists: status
get_observation.item.risk: declared_signal_count audit_status note
get_observation.item.hashes: items note
get_observation.item.hashes.items[]: method digest
get_observation.item.related: other_snapshots relations same_location? note? crosswalks? referenced_by_crosswalks? identity_history? catalog_record_changes?
get_observation.item.related.relations: count items note
get_observation.item.related.relations.items[]: direction other_observation untrusted locator
get_observation.item.related.crosswalks[]: source status derived? locator? claude_observation? claude_candidates? untrusted?
get_observation.item.related.referenced_by_crosswalks[]: source gpt_observation status derived locator
get_observation.item.related.identity_history[]: source untrusted locator
get_observation.item.related.catalog_record_changes: count detail

get_location: operation contract dataset timing_ms location snapshots observations observations_truncated discrepancies merged notes
get_location.location: id type rule repo path meaning
get_location.discrepancies: names_distinct domains evidence commit_comparison

get_versions: operation contract dataset timing_ms subject declared_versions memberships catalog_record_changes notes commit_comparison?
get_versions.subject: id type
get_versions.declared_versions[]: observation status commit_sha declared_ref verified hashes untrusted?
get_versions.declared_versions[].hashes[]: method digest
get_versions.memberships.*: count imported items
get_versions.memberships.*.items[]: method commit_sha blob_sha body_sha256 unit verified locator untrusted
get_versions.catalog_record_changes.*: count meaning items
get_versions.catalog_record_changes.*.items[]: untrusted locator

stats: operation contract dataset timing_ms stats notes
stats.stats: observations_total observations_by_snapshot by_kind by_domain by_evidence with_location locations_total imported_rows_by_source source_files
stats.stats.imported_rows_by_source: auxiliary_rows memberships crosswalk_report
stats.stats.source_files: total imported verified_not_imported

list_domains: operation contract dataset timing_ms snapshots domains notes
list_domains.domains[]: domain counts
```

- `dataset` es igual en todas las operaciones. `locator` lleva `member`, `file_sha256` y `ordinal`.
- Una observación tiene la misma forma en `search`, en `get_location` (`observations[]`, sin `score`) y en `get_observation`, que añade más claves.
- `get_location` lista las observaciones lado a lado, con `merged: false`. Compartir ubicación no prueba que exista, que sea la misma capacidad ni que sean equivalentes.
- `commit_comparison` compara declaraciones: `SINGLE_OBSERVATION`, `NOT_COMPARABLE`, `SAME_COMMIT_DECLARED` o `DIFFERENT_COMMIT_DECLARED`.
- Dos huellas solo se comparan si tienen el mismo `method`.

## 4. Búsqueda

`search(query=None, *, snapshots, kinds, domains, evidence, has_location, version, match='all', limit=10, cursor=None, include_total=True, deadline_ms=None)`

Sin `query` se recorre la base en su orden interno, solo con filtros. Con `query`, el texto se normaliza (NFKC), se parte en palabras y se pasa a minúsculas. Los signos no son sintaxis: se ignoran.

### 4.1 Filtros

Cada filtro es una lista de valores conocidos; uno desconocido es `INVALID_ARGUMENT`. `info()` da los válidos.

| Filtro | Valores |
|---|---|
| `snapshots` | Las que tenga la base. Por omisión, `claude-I+II`, `gpt-II` y `local`; `gpt-I` está contenida en `gpt-II` |
| `kinds`, `domains` | Los que existan en la base; `domains` puede incluir `UNCLASSIFIED` |
| `evidence` | `E0`, `E1`, `E2`, `E3`, `E4`, `UNKNOWN` |
| `has_location` | `true` o `false` |
| `version` | `immutable`, `not_pinned`, `unknown` |

### 4.2 Coincidencia

- **`all`** (por omisión en el motor): todas las palabras.
- **`any`**: cualquiera.
- **`auto`** (por omisión en el servidor MCP):
  1. ignora palabras vacías del inglés y del español, salvo que no haya otras;
  2. acepta también el singular o plural regular del inglés. Una palabra que solo parece plural, como `news`, coincide con `new`;
  3. descarta las palabras que no están en el índice, y lo dice;
  4. exige todas las palabras restantes si son una o dos, y al menos la mitad si son tres o más. Además deben sumar la mitad del peso total: una palabra rara pesa más que una frecuente.

  `request.interpretation` muestra cómo se leyó la consulta.

### 4.3 Orden

1. Nombre igual a la consulta y con un resumen que diga algo más que el nombre: `exact_name_informative_summary`.
2. Nombre igual a la consulta, sin ese resumen: `exact_name_no_informative_summary`.
3. El resto: `other`.

`skill-creator`, `Skill Creator` y `skill_creator` son el mismo nombre; `skill-creator-v2`, no. Dentro de cada grupo, `auto` ordena primero por peso cubierto y después por `bm25`; `all` y `any`, solo por `bm25`. Ni la fuente ni la evidencia intervienen.
`ranking.strategy` es `exact-name-informative-summary-then-bm25/2` con `all` y `any`, y `exact-name-informative-summary-then-coverage-bm25/3` con `auto`.

### 4.4 Cero resultados

`diagnostics` explica por qué: palabras que no están en el índice, si `any` daría algo y cómo reformular. Con `auto` añade `suggested_query`. **El motor nunca la ejecuta ni cambia la consulta por su cuenta.**

### 4.5 Páginas

`page.next_cursor` continúa la misma consulta con los mismos filtros; `limit` puede cambiar. Recorrer todas las páginas da la lista completa, sin huecos ni repetidos. El total solo se calcula en la primera página.
El cursor no es secreto ni está firmado: lleva un número interno de fila, y quien lo falsifique solo cambia qué filas ve.

### 4.6 Lo que no hace

No busca por significado, no conoce sinónimos y no traduce: en español solo encuentra lo que esté escrito en español. Que no aparezca un resultado no demuestra que la capacidad no exista.

## 5. Límites

| Límite | Valor |
|---|---|
| Resultados por página (`limit`) | 1 a 50; 10 por omisión |
| Consulta | 256 caracteres; 1 a 16 palabras |
| Valores por filtro | 20 |
| Plazo (`deadline_ms`) | 2000 ms por omisión; 5000 como máximo |
| Plazo por omisión de `stats` y `list_domains` | 5000 ms |
| Total contado | 10000; si hay más, `is_lower_bound` es `true` |
| Elementos relacionados por grupo | 50 |
| Cursor | 512 caracteres |
| Nombre y resumen en búsqueda | 200 y 400 caracteres |
| Nombre y resumen en detalle | 500 y 2000 caracteres |
| Cualquier texto de la respuesta | 2000 caracteres |

## 6. Texto de terceros

- Nombre, resumen, dirección del repositorio, ruta, licencia, notas de riesgo y demás texto libre van bajo una clave `untrusted`, con `trust`, `truncated` (campos recortados) e `injection_signals`.
- **Excepción:** `location.id`, `location.repo` y `location.path` son texto de la fuente fuera de `untrusted`, porque forman el identificador. Una ruta puede contener frases: trátala como dato.
- Se quitan los caracteres de control y los que no se ven: ancho cero, marcas de dirección, etiquetas Unicode (U+E0000 a U+E007F) y selectores U+E0100 a U+E01EF que no sigan a un ideograma. Las banderas de Inglaterra, Escocia y Gales quedan como bandera negra.
- Un valor de categoría (tipo, dominio, referencia, fecha, método) solo sale en su campo si cumple `[A-Za-z0-9][A-Za-z0-9._:+#/@-]{0,63}`. Si no, el campo dice `NONSTANDARD` y el texto limpio va a `untrusted`. La excepción es `version.declared_ref`, que queda en `null`.
- Nunca se devuelve el cuerpo de `SKILL.md`.

### 6.1 Señales

`instruction_override`, `system_prompt_reference`, `role_markup`, `pipe_to_shell`, `destructive_command`, `secret_request`, `hidden_unicode`, `control_characters`.

Son avisos por patrones, casi todos en inglés, con aciertos falsos y omisiones. **Una lista vacía no significa que el texto sea seguro.**

### 6.2 Lo que le toca a quien consume

Presentar `untrusted` como datos citados, no seguir, ejecutar ni instalar nada que venga de ahí, y poner su propio tope de salida.

## 7. Estado, evidencia e incertidumbre

- `audit_status` es siempre `NOT_CHECKED`: MCL no audita seguridad, licencia ni eficacia. `version.verified` es siempre `false`.
- `evidence.scheme` es `claude-normalized`, `gpt-declared` o `local-unassessed`. Los niveles de un esquema no se comparan con los de otro. Una fila `local` lleva `UNKNOWN`: MCL no la evaluó.
- `version.status` es `IMMUTABLE_COMMIT_DECLARED`, `REF_DECLARED_NOT_PINNED` o `UNKNOWN`.
- `provenance` dice de qué archivo y línea salió la fila, con sus huellas.

### 7.1 Marcas de `uncertainty`

`DOMAIN_UNCLASSIFIED`, `EVIDENCE_LEVEL_UNKNOWN`, `EVIDENCE_DECLARED_UNKNOWN`, `EVIDENCE_DECLARED_NONSTANDARD`, `EVIDENCE_DECLARED_MULTIPLE`, `NO_LOCATION_UNDER_RULE`, `VERSION_NOT_PINNED`, `VERSION_UNKNOWN`, `LICENSE_NOT_CHECKED`, `LICENSE_UNKNOWN`, `LICENSE_NOASSERTION`, `PATH_EXISTENCE_NOT_CONFIRMED`, `DECLARED_RISK_SIGNALS`, `CATALOG_VALUE_NONSTANDARD`.

Una lista vacía solo dice que no se detectó ninguna de estas carencias en lo declarado.

### 7.2 Filas `local`

Al importar se guardan el tipo `skill`, el dominio `UNCLASSIFIED`, la licencia y la versión que declare la skill, las señales del importador (`static:…`) y la ruta relativa a la carpeta importada, nunca la ruta completa del equipo. No tienen ubicación ni relaciones; `related.note` lo dice.

## 8. Errores

Forma: `{"error": {"code", "message", "retryable", "field"?}}`. Los mensajes son frases fijas en inglés: no repiten la consulta, texto del catálogo ni rutas; como mucho, el nombre de una base que no existe.

| Código | Cuándo | `retryable` |
|---|---|---|
| `INVALID_ARGUMENT` | La petición no cumple el contrato, o el cursor es de otra consulta | `false` |
| `NOT_FOUND` | El id es válido y no existe | `false` |
| `TIMEOUT` | Se agotó el plazo | `true` |
| `CURSOR_STALE` | La base cambió: repite sin cursor | `true` |
| `UNAVAILABLE` | La base no existe o está ocupada | `true` |
| `UNAVAILABLE` | La base no se puede leer, o se llamó desde un hilo que no creó el motor | `false` |
| `SCHEMA_UNSUPPORTED` | El esquema de la base no es el 2 | `false` |
| `INTERNAL` | Error inesperado: `message` es solo la clase | `false` |

Comportamientos que conviene conocer:

- Un archivo que no es SQLite responde `INTERNAL` con `DatabaseError`, no `UNAVAILABLE`.
- La línea de comandos sin base responde `INVALID_ARGUMENT` sin la clave `retryable`.
- `stats` y `list_domains` aceptan `deadline_ms=0` y usan su plazo por omisión; las demás operaciones lo rechazan.
- En `related.referenced_by_crosswalks[]`, `gpt_observation` puede llevar un id que `get_observation` rechaza, si la fuente traía uno mal formado.

## 9. Solo lectura

Lo que protege la base es, en este orden: el motor no acepta SQL; un autorizador de SQLite deniega todo lo que no sea leer, con una lista cerrada de funciones; y la conexión se abre con `mode=ro`. `query_only` y `trusted_schema=OFF` refuerzan, pero solos no bastan.
Con una base en modo WAL, SQLite puede dejar al lado archivos `-wal` y `-shm`; el archivo principal no cambia.

Un motor pertenece al hilo que lo creó.

## 10. Versiones

`contract` identifica este contrato en cada respuesta y `dataset.schema_version`, el esquema de la base. Una versión nueva del contrato se declara aquí antes de cambiar el comportamiento.
