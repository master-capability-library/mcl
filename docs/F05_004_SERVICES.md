# F05-004: servicios tipados, proyectos y candidaturas

Estado: **implementado y probado sobre fixtures** (biblioteca DEMO y base sintética de `tests/synth.py`; resultados en la sección 9).
No probado contra el catálogo real, sin GUI, sin instalación. Todo lo escrito aquí describe el código de `mcl_services/`.

## 1. Qué es y qué no es

`mcl_services` es la capa de casos de uso que compartirán la CLI y la futura GUI. La GUI no hace SQL directo: llama estas operaciones.

| Hace | No hace |
|---|---|
| Consultar el catálogo (envuelve `mcl_core.Engine`, sin reimplementar búsqueda ni ranking) | Instalar, actualizar o desinstalar capacidades (F05-005) |
| Vista previa/aplicación de importaciones, lotes, doctor, exportación, respaldo, versiones (envuelve `mcl_library`) | Aprobar seguridad: `audit_status` se copia del catálogo, nunca se mejora |
| Proyectos, candidaturas, estados de revisión, estados de autorización, historial | Ejecutar una autorización: **no existe ejecutor**; conceder no instala nada |
| Política de actor `user` / `agent` | Añadir herramientas MCP: el MCP sigue siendo de solo lectura y no importa este paquete |
| | Escribir el catálogo, la biblioteca (salvo `LibraryService` explícito), las fuentes o la memoria de experiencia |

Módulos (el repositorio está separado de los casos de uso):

- `errors.py`, `model.py`, `validation.py`: errores tipados, dataclasses inmutables, validación.
- `catalog.py` (`CatalogService`), `library.py` (`LibraryService`): envolturas.
- `projects_store.py`: SQL y reglas de seguridad de archivo. `projects.py` (`ProjectService`): casos de uso y política.
- `__main__.py`: CLI `python -B -m mcl_services`.

Dependencias: solo biblioteca estándar. `mcl_core` y `mcl_mcp` no importan `mcl_services` (hay una prueba que lo comprueba).

## 2. Errores

`ServiceError(code, message, field=None, retryable=False)`, `to_dict()` con la misma forma que `mcl_core`: `{'error': {code, message, retryable, [field]}}`.

| Código | Uso |
|---|---|
| `INVALID_ARGUMENT` | Entrada malformada (nombre, id, enum, razón, expiración) |
| `NOT_FOUND` | No existe, **o pertenece a otro proyecto** (no se revela la existencia) |
| `CONFLICT` | Nombre duplicado, `expected_revision` distinto, autorización abierta ya existente |
| `REFUSED` | Política, autorización o estado: actor `agent`, proyecto archivado, falta `confirm`, almacén no válido, transición inválida |
| `UNAVAILABLE` | Catálogo o almacén ocupado/no disponible (`retryable` según el caso) |
| `INTERNAL` | Cualquier excepción inesperada; solo mensaje genérico |

Los `CoreError` conservan su código (`INVALID_ARGUMENT`, `NOT_FOUND`, `TIMEOUT`, `CURSOR_STALE`, `SCHEMA_UNSUPPORTED`, `UNAVAILABLE`), su `field` y su `retryable`. Los mensajes son estáticos: nunca incluyen texto de catálogo, consultas, rutas ni nombres de proyecto. Excepción acotada: `LibraryService` reenvía (máx. 200 caracteres) la frase estática de `LibraryError`/`ImportRefused`/`ExchangeError`, escrita por MCL; el resto de excepciones de la biblioteca se reducen a una frase genérica. (Verificado por prueba para las rutas ejercitadas; no es una prueba exhaustiva de todas las frases de `mcl_library`.)

## 3. API interna de presentación

Todas las operaciones devuelven un `dict` JSON-serializable con `operation` y `contract` y lanzan `ServiceError`.

### CatalogService(db_path)
Apertura perezosa; un motor por hilo (el `Engine` está atado a su hilo); `close()` cierra el del hilo que llama; es gestor de contexto. Nunca escribe.
`info()`, `search(query=None, **argumentos_del_contrato)`, `get_observation(id)`, `get_location(id)`, `get_versions(id)`, `stats()` pasan tal cual al core.
`resolve_reference(obs_id)` devuelve la referencia mínima exacta: `{observation_id, location_id | None, version{status, commit_sha, declared_ref, verified: False}, dataset_token, audit_status}`. `location_id` es `None` si la regla no da ubicación (p. ej. importaciones locales); no se inventa.

### LibraryService(library_path)
`import_preview(dir, label=None)` (nada se escribe; devuelve `plan_sha256`), `import_apply(dir, plan_sha, label=None)` (re-escanea; `REFUSED` si falta, es inválido o difiere el `plan_sha256`), `batches()`, `remove_batch(batch, confirm=True obligatorio)`, `doctor()`, `export(out_dir)`, `backup(dest)`, `versions(key_o_obs_id)`. Reutiliza `mcl_library.skills_import`, `library` y `exchange` sin copiar su lógica.

### ProjectService(store_path, catalog=None, now=None)
`actor` es `'user'` o `'agent'`. Todas las modificaciones aceptan `expected_revision=None` (concurrencia optimista).

| Operación | Notas |
|---|---|
| `create_project(name, actor)` | |
| `list_projects(include_archived=False)` | Sin almacén: lista vacía, `store_exists: False`, **no crea nada** |
| `get_project(id)` | Proyecto con candidaturas y autorizaciones; incluye `activation` y la nota de selección |
| `rename_project(id, new_name, actor, expected_revision=None)` | |
| `archive_project` / `unarchive_project(id, actor, ...)` | Ya en ese estado: `REFUSED` |
| `delete_project(id, actor, confirm=True, purge_history=False, ...)` | Ver sección 6; `vacuumed`: `None` sin purga, `True`/`False` según si el `VACUUM` posterior pudo ejecutarse |
| `add_candidate(project_id, observation_id, actor, reason=None)` | Valida contra el catálogo; idempotente (`created: False` si ya existía) |
| `remove_candidate(project_id, candidate_id, actor)` | Elimina también sus autorizaciones |
| `set_review_state(project_id, candidate_id, state, actor)` | `proposed`, `under_review`, `selected`, `rejected`, `withdrawn` |
| `list_candidates(project_id)`, `compare_candidates(project_id, ids)` | La comparación es lado a lado, `merged: False`; agrupa por `location_id` igual sin fusionar |
| `propose_authorization(project_id, candidate_id, actor, expires_at=None)` | Una sola abierta por candidatura; no para `rejected`/`withdrawn`; expiración futura y máx. 366 días |
| `grant_` / `revoke_` / `expire_authorization(project_id, authorization_id, actor)` | La respuesta lleva `installed: False`, `activation: 'unavailable: no installer in this version'`. `grant` da `REFUSED` si la candidatura pasó a `rejected`/`withdrawn` después de la propuesta; revocar y expirar siguen permitidos |
| `history(project_id)` | Solo enums e ids opacos |

### Flujo de `add_candidate`
1. Validación sintáctica (el id se valida con el parser del core). 2. Lectura: proyecto existe y está activo; si la observación ya está, se devuelve la existente sin tocar el catálogo. 3. `resolve_reference` contra el catálogo **fuera** de la escritura: `NOT_FOUND` si no existe, `UNAVAILABLE` sin escribir si no hay catálogo. 4. Transacción `BEGIN IMMEDIATE` que reconfirma (idempotencia ante carreras y límites), inserta, sube `revision` y anota el historial.

## 4. Política de actor (política de servicio, no MCP)

`agent` solo puede **añadir candidaturas** (origen `agent_declared`, estado `proposed`) y **leer**. Todo lo demás con `agent` da `REFUSED`. La CLI usa siempre `user`. Es la regla que aplicarán los servicios cuando exista un host con agentes; hoy no hay ningún camino MCP hacia escrituras. Declarar `actor='user'` es una afirmación del llamador: la capa no autentica (limitación, ver sección 8).

## 5. Contrato `mcl-projects/0.1` (archivo SQLite separado)

`journal_mode=DELETE`, `foreign_keys=ON`, `busy_timeout=5000`, `secure_delete=ON`. Timestamps UTC `YYYY-MM-DDTHH:MM:SSZ`. Tablas:

- `meta(key, value)`: `contract = mcl-projects/0.1`.
- `projects(id 'prj_'+24 hex, name, name_key UNIQUE, state active|archived, created_at, updated_at, archived_at, revision)`. `name_key` = NFKC + casefold.
- `candidates(id 'cand_'+24 hex, project_id FK CASCADE, observation_id, location_id, declared_version, dataset_token, audit_status, review_state, origin user|agent_declared, reason <= 500, added_at, updated_at, UNIQUE(project_id, observation_id))`. `declared_version` es JSON con la versión **declarada** por la fuente y `verified: false`.
- `authorizations(id 'auth_'+24 hex, candidate_id FK CASCADE, scope 'install', state proposed|granted|revoked|expired, expires_at, decided_at, created_at)`. Transiciones: `proposed -> granted|revoked|expired`, `granted -> revoked|expired`; `revoked` y `expired` son terminales. La expiración por `expires_at` se evalúa al leer (`effective_state`); `state` es el almacenado. Conceder, revocar y expirar sobre el estado efectivo; `expire` explícito actúa sobre el estado almacenado (materializa).
- `history(id, at, project_id, action, subject_id, detail, actor)`: sin FK a propósito (sobrevive al borrado); solo enums e ids opacos.

Desviaciones menores y reversibles respecto del diseño de la directiva: columna `candidates.audit_status` (para conservar el valor del catálogo al añadir) y `history.actor`. Ambas son aditivas.

### Reglas de apertura del almacén
`REFUSED` si: el archivo contiene la tabla `observations` (un catálogo, aunque además declare `mcl-projects/0.1`), o `meta.contract` no es `mcl-projects/0.1`, o no es una base SQLite, o es una base en modo WAL (se detecta por la cabecera **sin abrirla con SQLite**: los almacenes son siempre `journal_mode=DELETE`; catálogos y bibliotecas son WAL), o la ruta es symlink, junction o reparse point, o no es un archivo regular, o la carpeta padre no existe o es ella misma symlink/junction/reparse point, o el nombre es el `-wal`/`-shm`/`-journal` de una base que existe al lado. Un archivo vacío se inicializa. Las lecturas nunca crean el archivo; las escrituras distintas de `create_project` sobre un almacén inexistente dan `NOT_FOUND` sin crearlo.

Orden de defensa en una escritura: comprobaciones de ruta y cabecera; identificación en solo lectura; **identificación en la propia conexión de escritura antes de cualquier `PRAGMA` que pueda reescribir el archivo** (`journal_mode`); nueva identificación dentro de `BEGIN IMMEDIATE`. Las aperturas de solo lectura usan una URI `file:` con la ruta codificada (como `mcl_core.readonly`), de modo que `#`, `%` o `?` en un nombre no seleccionan otro archivo. `VACUUM` reidentifica el archivo antes de ejecutarse.

Solo se inspeccionan el último componente de la ruta y su carpeta padre; no se resuelven enlaces en ancestros más altos (UNKNOWN si importa para el modelo de amenazas de F05-005). Entre las comprobaciones y la apertura existe una ventana TOCTOU: un catálogo puesto en ese instante sigue siendo rechazado sin modificarse (probado simulando la sustitución), pero un archivo SQLite vacío ajeno sí se inicializaría.

## 6. Reglas, límites, borrado e historial

- Nombre: 1-80 caracteres tras NFKC y `strip`; rechaza controles, saltos de línea, bidi y cero ancho (categorías Unicode C* y Zl/Zp), rellenos invisibles de otras categorías (U+034F, U+115F, U+1160, U+17B4, U+17B5, U+180B-U+180F, U+2800, U+3164, U+FFA0, selectores de variación U+FE00-U+FE0F y U+E0100-U+E01EF; esto también rechaza emojis con selector de variación), rutas (separador inicial, `~`, letra de unidad, UNC), correos y apariencia de secreto (incluye cadenas de 32 o más caracteres sin espacios). Unicidad sin distinguir mayúsculas.
- Razón: opcional, <= 500 caracteres, mismas restricciones de rutas/correos/secretos. Ojo: son heurísticas; no sustituyen a un detector de secretos.
- Límites: 1000 proyectos, 500 candidaturas por proyecto, 2 a 20 ids al comparar.
- Proyecto archivado: solo lectura; `REFUSED` al renombrar o modificar candidaturas y autorizaciones. Se puede desarchivar o eliminar.
- Aislamiento: operar una candidatura o autorización con otro `project_id` da `NOT_FOUND`.
- Concurrencia: cada operación abre su conexión; las escrituras usan `BEGIN IMMEDIATE`. Una transacción por operación: un fallo a mitad deja el estado y la `revision` intactos.
- **Borrado** (`confirm=True` obligatorio): elimina las filas de proyecto, candidaturas y autorizaciones de ese proyecto en el almacén de proyectos. No toca biblioteca, fuentes, catálogo, memoria de experiencia ni otros proyectos. El `history` se conserva (ids opacos) salvo `purge_history=True`, que lo borra y ejecuta `VACUUM`. **Límites del borrado físico**: con `secure_delete` y `journal_mode=DELETE` las páginas liberadas se sobrescriben en el archivo, pero las copias hechas fuera de MCL (respaldos, caché del sistema, nivelación de desgaste de SSD, sistemas de archivos con instantáneas) no están bajo su control. Sin `purge_history`, el historial conserva ids opacos y acciones, no nombres.
- Seleccionar no es instalar ni aprobar: la salida lo dice (`note`) y conserva `audit_status` del catálogo.

## 7. CLI

`python -B -m mcl_services <grupo> <orden> ... --store ALMACEN [--library BIBLIOTECA]`; imprime JSON con el aviso: *MCL puede cometer errores. Verifica la información importante y revisa las capacidades antes de utilizarlas.* Salida 0 correcto, 2 error o rechazo.

- `projects create|list [--all]|show|rename|archive|unarchive|history`, `projects delete ID --yes [--purge-history]`
- `candidates add PROYECTO OBS [--reason R] --library BIB`, `remove`, `list`, `review PROYECTO CAND ESTADO`, `compare PROYECTO CAND CAND...`
- `authz propose PROYECTO CAND [--expires ISO]`, `authz grant|revoke PROYECTO AUTH`

Ejemplo sobre la biblioteca demo: `python -B -m mcl_library demo biblioteca.sqlite`, luego `projects create Alpha --store proyectos.sqlite`.

## 8. Limitaciones conocidas

- El actor es declarado por el llamador, sin autenticación; la política protege contra errores de integración, no contra un llamador hostil con acceso al proceso.
- Las heurísticas de rutas/correos/secretos pueden rechazar nombres legítimos largos y no detectan todos los secretos.
- La referencia guarda el `dataset_token` (16 caracteres) del momento de añadir; no hay re-validación automática si el catálogo cambia después.
- `LibraryService` hereda las restricciones de `mcl_library` (p. ej. no escribe bibliotecas con instantáneas de investigación). También heredaba el defecto preexistente de URI sin codificar de `doctor`/`exchange`. El integrador lo corrigió en F05-004 junto con `mcl_experience/store.py`; véase `tests/test_uri_paths.py` y `docs/F05_004_MANTENIMIENTO.md` §3.
- El borrado físico tiene los límites de la sección 6.
- Junctions: se prueban con junctions reales de Windows creadas con `_winapi.CreateJunction` (módulo interno de CPython, biblioteca estándar) como almacén y como carpeta padre; en otros sistemas esa prueba se omite y queda la prueba con `stat` simulado. Symlinks: symlink real cuando el sistema lo permite (en esta ejecución se pudo crear).
- Rutas UNC (`\\servidor\recurso\...`): no probadas. Inferencia: la URI de solo lectura tiene la misma limitación que `mcl_core.readonly` (SQLite rechaza una autoridad distinta de vacía o `localhost`), así que un almacén UNC daría `REFUSED` al leer.
- La identificación dentro de `BEGIN IMMEDIATE` no tiene prueba que la aísle (las capas anteriores la cubren); protege la carrera de inicialización simultánea.

## 9. Datos de prueba y resultados

`tests/test_services.py`: todo en directorios temporales; biblioteca DEMO creada con `mcl_library demo` (skills sintéticas de `examples/demo_skills`) y, para la comparación de una misma ubicación, la base sintética de `tests/synth.py` (observaciones `claude-I+II:MC-000001`, `gpt-I:S-AAA0000001`, `gpt-II:S-AAA0000001` comparten ubicación). No se abre el catálogo real.

Cubre: dos proyectos con candidaturas distintas y detalle, referencia inexistente y malformada, idempotencia, hilos y procesos concurrentes (un solo ganador por nombre, una sola fila por candidatura), archivado y borrado aislados con sha256 de la biblioteca idéntico, recuperación tras fallo inyectado a mitad de transacción, entradas hostiles (bidi, cero ancho, rutas, 10.000 caracteres, NUL, correos), rechazo de catálogo como almacén, otro contrato, archivo ajeno, carpeta inexistente, symlink, política de actor, transiciones válidas e inválidas, expiración con reloj inyectado, comparación sin fusión, mapeo de errores del core, ausencia de rutas y nombres en mensajes, CLI de punta a punta con `subprocess`, y que `mcl_core`/`mcl_mcp` no importan `mcl_services`.

Resultado de la implementación: 62 pruebas, 0 fallos, 0 errores, 0 omitidas.

### Revisión adversarial (tarea B)

Una revisión adversarial adicional (otro agente del **mismo proveedor**: no es validación independiente) encontró defectos reproducibles; para cada uno se escribió primero una prueba que fallaba (clase `AdversarialReview`) y después la corrección:

1. URI `file:` sin codificar en las aperturas de solo lectura: con `#` en la ruta, las lecturas abrían otro archivo (creaban un archivo suelto, no veían el almacén) y, sobre una copia WAL de la biblioteca DEMO, `create_project` respondía `REFUSED` **después** de cambiarla de WAL a DELETE (sha256 distinto). Con `%41` el almacén quedaba inutilizable tras crearse.
2. `write()` ejecutaba `PRAGMA journal_mode=DELETE` antes de identificar el archivo en su propia conexión.
3. Abrir un catálogo WAL en solo lectura para rechazarlo dejaba archivos `-wal`/`-shm` a su lado; ahora se rechaza por la cabecera.
4. Se aceptaba como almacén el `-wal` de 0 bytes de una biblioteca abierta (escribía dentro del archivo WAL de un catálogo) o su `-journal`.
5. Una junction real como carpeta padre se aceptaba (el documento decía que la carpeta padre se revisaba).
6. Rellenos invisibles (p. ej. U+3164) aceptados en nombres y razones.
7. `expires_at` con desplazamiento extremo daba `INTERNAL` en vez de `INVALID_ARGUMENT`.
8. Un fallo de `VACUUM` tras un borrado ya confirmado se devolvía como error `UNAVAILABLE` reintentable (el reintento daba `NOT_FOUND`); ahora `vacuumed: False`.
9. Las respuestas de `add_candidate` (idempotente) y `set_review_state` mostraban `authorizations: []` aunque hubiera autorizaciones.
10. Se podía conceder una autorización de una candidatura rechazada o retirada después de proponerla.
11. `LibraryService` daba `INTERNAL` ante rutas de tipo incorrecto.

Se añadieron además pruebas para huecos detectados por mutación: que las filas borradas sin purga no quedan en el archivo (`secure_delete`), que la purga ejecuta `VACUUM`, que un catálogo sustituido tras las comprobaciones no se modifica y que un catálogo que declara `mcl-projects/0.1` sigue rechazándose.

Resultado tras la revisión (esta sesión): `python -B tests/test_services.py` ejecutó 76 pruebas, 0 fallos, 0 errores, 0 omitidas; `tests/test_release_check.py` 4, `tests/test_library_import.py` 20 y `tests/test_exchange.py` 9, todas sin fallos. Estos resultados son sobre fixtures; no son evidencia sobre el catálogo real.

## 10. Pendiente

GUI (consumirá estas operaciones); instalación y destinos autorizados (F05-005, requiere threat model y gate); integración con memoria de experiencia y con eventos (hoy independientes); autenticación real del actor si hay un host multiagente; ADR formal si se decide mover alguna decisión menor de este documento.

## 11. Nota de F05-005 (2026-12-12)

Este documento describe el contrato `mcl-projects/0.1` tal como se aceptó en F05-004 y se conserva sin reescribir. La rama de F05-005 lo sustituye por `mcl-projects/0.2`, con cambios **incompatibles** que requieren aceptación del fundador:

- un almacén 0.1 ya no se abre: exige `store migrate` (explícita, atómica, idempotente);
- `propose_authorization` y `grant_authorization` (y `authz propose|grant`) responden siempre `REFUSED`; los registros existentes quedan como `LEGACY_DECLARED_NON_EXECUTABLE`, que solo se pueden consultar, revocar y caducar;
- el DTO de candidatura cambia `authorizations` por `legacy_authorizations` y `reason` por `untrusted.reason`;
- borrar un proyecto deja una lápida y devuelve más recuentos;
- `ProjectService` acepta un cuarto argumento opcional, `on_invalidate`.

Las secciones 3 a 7 de arriba valen para lo demás. Lo nuevo (planes, Manager, verificación, migración, CLI) está en `docs/F05_005_MANAGER.md`; la decisión y sus límites, en `docs/ADR-AUTH-001_AUTORIZACION_E_INSTALACION.md`. La suite `tests/test_services.py` conserva sus 76 pruebas; 20 cambiaron de expectativa por estos motivos.

**Nota de G03 S01 (2026-12-29):** en `LibraryService`, los textos del paquete (`name`, `summary`, `license`, `locator`, `original_key`, `same_content_as`, `already_present`) salen dentro de `untrusted`; antes salían fuera, contra F-06. Cambia la forma del DTO: quien lea `accepted[].name` debe leer `accepted[].untrusted.name`. En este repositorio solo lo usaban las pruebas.
