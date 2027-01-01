# F05-004 bloque F: remanente de F05-003 y planes guiados de mantenimiento

**Estado:** planes de solo lectura implementados y probados sobre fixtures (`mcl_library/maintenance.py`, `tests/test_maintenance.py`). **Desinstalación real: NOT_STARTED.** **Actualización real guiada: NOT_STARTED** (solo hay plan). El módulo no lo importan `mcl_core` ni `mcl_mcp`. **Desde S01 (2026-12-29)** los dos planes tienen comando y existe un diagnóstico unificado (§6); las secciones 1 a 5 conservan el estado de F05-004.

Clasificación: **[V]** verificado en esta sesión con pruebas, **[H]** evidencia local histórica, **[P]** propuesta, **[U]** UNKNOWN.

## 1. Remanente de F05-003: qué ya estaba probado y qué se añadió

| Comprobación (directiva §05 F) | Evidencia previa | Añadido en este bloque |
|---|---|---|
| Intercambio sin duplicados | `tests/test_exchange.py::test_round_trip_is_lossless_and_idempotent` (reimportar da 0 insertados, 8 `already_present`). [H] | Idempotencia con dos versiones del mismo lugar. [V] |
| Preservación de versiones | `test_history_of_one_place_...` (historial dentro de una biblioteca). [H] | Las dos versiones de un `original_key` sobreviven a exportar → importar con el mismo orden, ids, `declared_ref`, licencia, hash de paquete, señales y lista de cambios. [V] **No** se conserva la fecha: `imported_at` es la hora de importación en la biblioteca destino (el `consulted_at` exportado se valida pero se descarta; comportamiento preexistente de `exchange.py` observado en la revisión adversarial, que hizo fallar de forma intermitente una comparación completa). |
| Rechazo de archivos hostiles | `test_tampered_or_truncated_files_are_refused`, `test_hostile_records_...`, `test_size_limits_and_decompression_bomb`. [H] | Nada nuevo: ya cubierto. |
| Restauración sobre fixture | `tests/test_f02_hardening.py::Restore` (restaurar un gzip hecho a mano, digest erróneo, truncado, salida existente). [H] | Cadena real `code/backup_db.py` → `code/restore_db.py`: sha256, `integrity_check`, conteos, `row_sha256` y búsqueda **idénticos** a la fuente. Restauración del backup de la API (`ex.backup`) a ruta nueva con las mismas comprobaciones. Negativa a sobrescribir (restaurar y respaldar). [V] |

Qué **no** demuestra esto: que la restauración funcione en la base real de producción (no se tocó), ni en otra máquina o sistema operativo, ni con bibliotecas muy grandes más allá del límite de expansión de `restore_db.py`. Las firmas de intercambio no existen (el hash protege contra corrupción, no contra suplantación). [U] para esos casos.

No se atribuye PASS a R02, R03, R13 ni R15 solo porque existan los comandos `export`, `versions` y `backup`.

## 2. `uninstall_plan` (dry-run)

```python
from mcl_library import maintenance as M
plan = M.uninstall_plan(libraries=[...], project_store=..., experience_store=..., events_dir=..., backups=[...], with_sha=False)
```

Entradas: **rutas explícitas y absolutas** de cada rol. El plan nunca explora fuera de ellas.

Salida: `artifacts` con `role`, `path`, `type` (`file`, `directory`, `link`, `missing`, `other`), `bytes`, `sha256` opcional (`with_sha=True`; se omite por encima de 256 MiB y se avisa), `action`, `recognized` y `warnings`; además `rejected`, `warnings`, `summary` y `prerequisites`.

Reglas que las pruebas fijan: [V]

- **Nunca borra, mueve, escribe ni crea nada.** Una prueba compara nombres, tamaños y sha256 de todo el árbol antes y después. Otra comprueba por AST que el módulo no usa `unlink`, `rmtree`, `rename`, `write_text`, `utime`, `os.open`, `.open()` en modo distinto de `rb`, conexiones SQLite sin URI, sentencias distintas de `SELECT`/`PRAGMA` de lectura, funciones de `migrate` que no sean de lectura, `shutil` ni `subprocess`; una tercera prueba comprueba que ese guardián detecta esas formas (antes de la revisión adversarial, `Path.open('w')`, `os.open`, `os.utime` y una conexión de lectura y escritura pasaban la comprobación). Otra prueba intercepta en tiempo de ejecución cada `sqlite3.connect` y exige URI con `immutable=1` o `mode=ro`.
- **No sigue symlinks, junctions ni *reparse points*.** Un enlace dentro de un almacén se reporta como `link` con «not touched» y su destino no se lista; si la propia ruta indicada es un enlace, no se inspecciona su destino; si **un directorio padre** de la ruta indicada es un enlace, la ruta se reporta como `behind_link` con «unknown: not touched (path traverses a link)» y no se inspecciona (corrección de la revisión adversarial: antes se proponía borrar un archivo que en realidad vivía fuera, a través de una junction). (En esta máquina se probaron los enlaces con junctions; en plataformas que no permitan crearlos esas pruebas se saltan con aviso.)
- **Rechaza rutas** relativas, con `..`, vacías, raíz del sistema, contenedores de sistema o de usuarios (sin distinguir mayúsculas: antes `users` en minúsculas pasaba) y el propio directorio personal del usuario. Lo no reconocido para un rol se marca `unknown: not touched` (por ejemplo un `.txt` dentro del almacén de proyectos). Los respaldos se proponen como `keep by default`.
- **Cada ruta declarada conserva su rol** aunque esté dentro de otro directorio declarado (corrección de la revisión adversarial: un directorio de respaldos declarado dentro de un directorio de bibliotecas declarado se clasificaba como biblioteca y se proponía borrarlo en vez de conservarlo).
- Listado acotado (5000 entradas) con aviso si se trunca; duplicados se listan una vez. Un archivo ilegible o bloqueado deja `sha256: null` con aviso y no aborta el plan.
- Una biblioteca nombrada incluye sus compañeros `-wal`, `-shm` y `-journal` si existen.

Limitaciones: el reconocimiento por rol se basa en extensiones y nombres, no en abrir los archivos; no se lee el contenido del almacén de proyectos ni de eventos (corrección del integrador tras la revisión de consistencia: el almacén de proyectos **sí** existe, `mcl-projects/0.1` en `mcl_services/projects_store.py`; los eventos son un prototipo aislado con formato definido en ADR-EVT-001 §9, sin integrar). **Pendiente [P]:** en un directorio de eventos, el plan solo reconoce `*.jsonl`. Los compañeros `.lk`, `.retention.lock` y la lápida `.revoked` salen como `unknown: not touched`, y propone borrar un `ev-*.jsonl` sin comprobar si está activo (bloqueado por su `.lk`), cosa que `mcl_events` nunca hace. Antes de usarlo con eventos reales debe reconocer ese formato, marcar como activos los archivos con `.lk` bloqueado y remitir a `revoke_all` como vía de borrado. La experiencia opt-in y los registros de eventos son datos del usuario; borrar archivos no alcanza las copias que el usuario hizo por su cuenta.

## 3. `update_plan` (dry-run)

```python
plan = M.update_plan(library, backup=optional_backup_path, migrations_dir=None)
```

- Compara `user_version` de la biblioteca con las migraciones que trae este repositorio mediante `code/migrate.py::status` (detecta deriva de hash, libro de migraciones inconsistente y una versión **más nueva** que las migraciones disponibles: en esos casos devuelve `status: error`, no un plan).
- Si hay migraciones pendientes, **exige un backup verificado**: ruta absoluta explícita, archivo regular (no enlace), **distinto de la biblioteca** (ni la misma ruta, ni un alias, ni un enlace duro), autocontenido (WAL vacío), SQLite legible, `integrity_check == ok`, misma versión de esquema, mismos conteos de filas y **mismo resumen de contenido** que la biblioteca. Si no, `ready_to_apply` es `False` y dice por qué.
- El resumen de contenido es un sha256 sobre `(snapshot, source_id, row_sha256)` de todas las observaciones y `(snapshot, archive, member, sha256, bytes)` de todos los archivos fuente, con orden total.
- `applied` es siempre `False`. Aplicar sigue siendo `code/migrate.py --backup ...` con confirmación explícita, fuera de este módulo.
  - **Desde F05-004-R1 (hallazgo F-10):** `migrate.py` también verifica el respaldo por sí mismo antes de aplicar, con la misma identidad lógica de `code/db_identity.py` y en la misma instantánea de lectura que el estado.
  - Su `--status`, y una corrida sin migraciones pendientes, leen con `mode=ro` (sin `immutable=1`), así que nunca integran el WAL en el archivo principal.
  - El detalle está en `docs/proposals/JOURNAL_MODE_POLICY.md` §1.
  - **Desde F05-004-R1.1 (GPT-R1-02, `tests/test_profile_identity.py`):** antes de leer el respaldo, la base debe ser compatible con el perfil MCL de su propia versión, derivado de `code/001.sql` y de las migraciones del directorio en uso; el respaldo también debe serlo. Una base ajena con las tablas `observations` y `source_files`, junto con su copia exacta, ya no se migra, y no se abre en escritura.
  - **Desde F05-004-R1.1 (GPT-R1-01, `tests/test_migrate_atomic.py`): una sola transacción de escritura para toda la corrida.**
    - Tras verificar el respaldo, la base se abre con `mode=rw` (nunca se crea) y `autocommit=True`, y toma `BEGIN IMMEDIATE` con espera acotada (`LOCK_TIMEOUT_S` = 2 s). Si otro escritor tiene el bloqueo, se rechaza (`another connection is writing`) en lugar de esperar 5 s y fallar con un `OperationalError` sin tipo.
    - **Con el bloqueo tomado** se vuelven a comprobar la versión, la identidad lógica y el perfil frente a la instantánea verificada (si cambiaron: `changed after the backup was verified`, no se aplica nada), y se vuelve a verificar el respaldo.
    - Cada migración corre en su propio `SAVEPOINT`. Ninguna otra conexión puede escribir entre dos migraciones y ningún lector ve una corrida a medias. Un *authorizer* rechaza `BEGIN`, `COMMIT`, `ROLLBACK`, `SAVEPOINT` y `RELEASE` escritos dentro de un archivo de migración, para que nada libere el bloqueo antes de tiempo (los `BEGIN … END` de un `CREATE TRIGGER` no cuentan y se aceptan).
    - Semántica medida antes de diseñar (`P0_probe_a_txn`, Python 3.12.7 y SQLite 3.45.3): con `autocommit=True`, `executescript` no confirma, `commit()` y `rollback()` no hacen nada, `ROLLBACK TO` deshace sin soltar el bloqueo y `mode=rw` no crea el archivo. Con el control heredado, `executescript` sí confirmaba de forma implícita.
    - **Contrato conservado:** si una migración falla (una excepción de su SQL, con la transacción aún abierta), se deshace hasta su *savepoint*, las anteriores de la misma corrida se confirman y se relanza el error. Es el mismo resultado observable que el del ejecutor histórico.
    - **Incompatibilidad explícita, pendiente de aceptación del fundador:** si el proceso termina de forma abrupta, si SQLite termina por sí mismo toda la transacción (`RAISE(ROLLBACK)`, ciertos errores de E/S o memoria), si falla el `COMMIT` o ante `KeyboardInterrupt`/`SystemExit`, **no se conserva nada de la corrida**. Antes quedaban aplicadas las migraciones confirmadas hasta ese punto. Las pruebas `ContractChange` de `tests/test_migrate_atomic.py` lo documentan. **Aceptada por el fundador el 2026-12-12** (F05-004 FINAL, decisión D-08; ADR-F03-008, decisión fechada); la etiqueta «pendiente de aceptación» se conserva como historia.
    - `migrate.apply` conserva su modo autónomo (una transacción por migración) cuando la conexión no está en una transacción; es el que usa `mcl_library.library.create`.
- La biblioteca se abre en solo lectura mediante una URI codificada con `Path.as_uri()`. Detalle verificado: una base en modo WAL abierta con `mode=ro` **crea archivos `-shm` y `-wal`**. Por eso, si el WAL está vacío, el plan abre con `immutable=1` y no deja archivos; con marcos pendientes en el WAL usa `mode=ro` y avisa de cerrar a los escritores. Una prueba comprueba que el árbol queda byte a byte igual.

Correcciones de la revisión adversarial (cada una con una prueba que fallaba antes): [V]

- **(alta)** La URI se construía con la ruta sin codificar (`file:{ruta}?immutable=1`). Un `#` en la ruta (por ejemplo un directorio `C#lib`) o un `%41` hacían que SQLite descartara el parámetro de solo lectura y abriera **otro archivo en modo lectura-escritura-creación**, dejando un archivo vacío fuera de las rutas indicadas y devolviendo un estado erróneo.
- **(media)** La propia biblioteca, un alias con otras mayúsculas o un enlace duro se aceptaban como «backup verificado» (`ready_to_apply: true`).
- **(media)** Un backup de otra biblioteca con los mismos conteos se aceptaba como verificado; ahora se compara el resumen de contenido.
- **(baja)** Una ruta de backup relativa se aceptaba; un backup con WAL no vacío se abría con `mode=ro` (creando archivos junto al backup) y se daba por verificado aunque el archivo solo no fuera autocontenido.

Limitaciones: el resumen de contenido usa `row_sha256` (huella de la fila de origen), no el texto almacenado: una edición directa por SQL de `name` o `summary` que no actualice `row_sha256` no se detectaría (no es el caso de uso: el backup se compara con la biblioteca de la que procede). `immutable=1` supone que no hay escritores concurrentes; un plan calculado mientras otro proceso escribe puede ser inexacto (nunca dañino: no escribe). Un *journal* de reversión pendiente (`-journal` caliente tras una caída) no se detecta con `immutable=1`. Se prueba con la migración 002 y fixtures sintéticos; migraciones futuras no están probadas. Con el catálogo real no se ejecutó (coste del resumen de contenido: UNKNOWN).

Defecto preexistente fuera de este bloque, reportado al integrador: `mcl_library/exchange.py` (`export`, `versions`, `backup`), `mcl_library/library.py` (`doctor`) y `mcl_experience/store.py` construían la URI de la misma forma sin codificar. Reproducido en la revisión sobre temporales: con un `#` en la ruta de la biblioteca, `python -B -m mcl_library backup` producía un backup **vacío** que declaraba `integrity_check: ok` y dejaba un archivo vacío junto al directorio.

**Corregido por el integrador en F05-004** (mismo commit que `tests/test_uri_paths.py`): las cuatro aperturas usan `Path.resolve().as_uri() + '?mode=ro'`; `exchange` rechaza una biblioteca inexistente antes de abrirla (antes se creaba vacía); `mcl_experience.Store` identifica el archivo también en la conexión de escritura antes de `PRAGMA journal_mode`. `tests/test_uri_paths.py` (6 pruebas) cubre `doctor`, `backup`, `export`, `versions` y el almacén de experiencia con `C#dir/lib#1.sqlite`, `l%41b.sqlite` y `a b#c.sqlite`. Primero se ejecutó en rojo contra el código sin corregir (4 errores y 1 fallo) y después en verde. También se corrigió `code/migrate.py`, que aceptaba la propia base como `--backup`; tiene una prueba nueva en `tests/test_f02_hardening.py`. Límite: un WAL leído con `mode=ro` sigue creando sus `-wal`/`-shm` junto a la biblioteca, que es el comportamiento normal de SQLite.

## 4. Qué está probado y qué no

| Tema | Estado |
|---|---|
| Planes de desinstalación y actualización sobre temporales y fixtures sintéticos | Implementado y probado. [V] |
| Desinstalación real (borrado, confirmación por artefacto, rollback) | **NOT_STARTED** |
| Actualización real guiada con restauración si falla | **NOT_STARTED** (la migración transaccional y el rechazo sin backup ya existían en `code/migrate.py`, [H]) |
| Operación sobre una instalación real del usuario | No ejecutada. Ningún comando la opera. |
| Comando de CLI/GUI para los planes | No existe. Se propone que la futura GUI los consuma sin reimplementarlos. [P] |
| Otra máquina, otro sistema operativo, segundo usuario | [U] |

## 5. R15 (CLI, diagnóstico, backup, restore y desinstalación)

R15 **no** pasa a PASS con este trabajo. Hay: `doctor`, `backup`, restauración verificada sobre fixture, plan de actualización y plan de desinstalación. Faltan: desinstalación real con confirmación, restauración en una instalación real, comprobación en una segunda máquina, diagnóstico unificado. El defecto preexistente de URI en `backup`/`doctor`/`export`/`versions` (sección 3) quedó corregido y probado sobre fixtures. Estado propuesto: IN_PROGRESS, con esta evidencia citada y las lagunas anteriores listadas.

## 6. Comandos añadidos en S01 (2026-12-29)

```
python -B -m mcl_library update-plan LIBRARY [--backup FILE]
python -B -m mcl_library uninstall-plan [--library F]... [--project-store F] [--experience-store F] [--backup F]... [--with-sha]
python -B -m mcl_library diagnose [--library F] [--experience-store F] [--project-store F]
```

Los tres solo leen. Ninguno ejecuta una actualización ni una desinstalación, y no existe un comando que lo haga. Pruebas: `tests/test_s01_core_cli_plans.py` y `tests/test_s01_core_diagnosis.py`; en cada caso comparan la carpeta completa (nombres, tamaños, fechas y sha256, auxiliares incluidos) antes y después.

**Planes.**

- Una ruta relativa se completa con la carpeta actual; `..` se rechaza, como en el módulo. Un rechazo sale con código 2 y `error.code = REFUSED`.
- `uninstall-plan` no ofrece carpetas de eventos: el plan no sabe qué segmentos están en uso (pendiente [P] de §2).
- Corrección: `update_plan` abría con `mode=ro` una biblioteca con cambios pendientes en su `-wal`, lo que creaba o reescribía su `-shm`. Ahora no deja rastro. Si falta el `-shm`, se niega y pide ejecutar `doctor` una vez, que sí lo crea.

**`diagnose`.** Revisa en una pasada los archivos que se le nombren y responde con códigos fijos, conteos y una explicación en `help` de cada código que aparezca.

- Código de salida: 0 sin problemas, 1 con problemas, 2 si no se nombró nada.
- **No imprime contenido privado:** ni nombres de proyectos, etiquetas, notas, motivos, nombres de capacidades ni carpetas. Solo sale el nombre de cada archivo, que escribió el usuario.
- Biblioteca: integridad, libro de migraciones, perfil MCL, disparadores ajenos, referencias rotas, índice de búsqueda y conteos.
- Almacenes: contrato y versión, tablas y columnas, disparadores ajenos o faltantes, integridad, referencias rotas y conteos. Avisa si quedaron páginas libres tras un borrado de experiencias (`DELETED_DATA_MAY_REMAIN`) o ejecuciones sin terminar.
- Si se nombra la biblioteca junto con un almacén, cuenta cuántas capacidades registradas ya no están en ella (`observations_not_in_library`).
- `mcl_library` no importa la memoria ni los servicios: lo que debe cumplir cada almacén está escrito en `diagnosis.STORES`, y una prueba lo compara con el esquema de su dueño.

**Cómo se lee sin dejar rastro (`mcl_library/quiet.py`).** Medido con SQLite 3.45.3 en Windows:

| Estado del archivo | Apertura |
|---|---|
| Diario de reversión (experiencias, proyectos, respaldos) | `mode=ro` |
| WAL sin cambios pendientes | `immutable=1` |
| WAL con cambios pendientes y con `-shm` | `mode=ro&readonly_shm=1` |
| WAL con cambios pendientes y sin `-shm` | se niega: `WAL_PENDING` |
| Escritura interrumpida (`-journal`) | se niega: `JOURNAL_PENDING` |

**Si una escritura se cortó** (proceso terminado, corte de energía), no borres el `-journal`: contiene lo que falta en el archivo.

- **Biblioteca en modo WAL** (`init`, `demo`, `restore`): se recupera sola al abrirla.
- **Biblioteca que es copia directa de un respaldo:** conserva un `-journal`. Los comandos que solo leen se niegan y piden ejecutar una vez `python -B -m mcl_library compact LIBRARY`; repetir la importación también sirve. SQLite deja la biblioteca como estaba antes de esa escritura.
  - Si lo que se cortó fue una migración, `compact` la recupera y se niega por el esquema anterior. Después ya se puede respaldar y migrar.
- **Almacén de experiencias:** cualquier comando lo recupera, también `status`.
- Antes de recuperar nada, MCL comprueba el archivo en una copia temporal privada, que borra al terminar. Si el proceso muere mientras se comprueba, esa copia queda en la carpeta temporal del usuario (`mcl-*`) con su contenido legible; hay que borrarla a mano. Necesita espacio para esa copia. Un archivo que no es de MCL conserva sus bytes y su `-journal`.
- Un catálogo de investigación en ese estado también se rechaza sin tocarlo.

Límites:

- `immutable=1` no toma bloqueos. `diagnose` compara el estado del archivo antes y después, y descarta el resultado si alguien escribió (`CHANGED_DURING_CHECK`). `update-plan` y `diff` no hacen esa comparación.
- `readonly_shm` es un parámetro que SQLite implementa pero no documenta; si una versión futura lo ignorara, las pruebas de carpeta idéntica fallarían.
- `doctor` sigue usando `mode=ro` y puede dejar `-wal` y `-shm`. La política general sigue pendiente en `docs/proposals/JOURNAL_MODE_POLICY.md`.
- Un diagnóstico limpio dice que el archivo está completo y es de la versión esperada; no dice quién lo escribió.
- Probado solo sobre *fixtures* sintéticos, en este equipo.
