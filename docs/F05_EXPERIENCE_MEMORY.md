# Memoria de experiencias, contrato `mcl-experience/0.1` (`mcl_experience`)

**Estado:** primer componente implementado y probado (10 pruebas), sin integrar en `main`.

Parte de `PROPUESTA_MEMORIA_EXPERIENCIAS.md` (F05-001) y la amplía con los eventos del §D2 de la directiva v2.0.

## Garantías (probadas)

| Garantía | Prueba |
|---|---|
| **Desactivada por defecto:** sin consentimiento no se escribe nada, ni siquiera se crea el archivo. No hay ubicación implícita: la ruta siempre es explícita (`--store` o `MCL_EXPERIENCE`). | `test_off_by_default_writes_nothing` |
| **Consentimiento por proyecto:** `disable` detiene el registro y conserva los datos | `test_consent_is_per_project_and_disable_stops_recording` |
| **Contrato de eventos:** `used` exige autorización del usuario; `outcome` exige resultado y tipo de evidencia; solo `outcome` lleva resultado; un agente no puede registrar una «declaración del usuario» | `test_event_contract`, `test_sql_check_blocks_unauthorized_use_even_without_python` |
| **Privacidad:** se rechazan notas o etiquetas con rutas, correos o secretos, y notas de más de 500 caracteres. No se guardan consultas, *prompts*, archivos ni código. | `test_privacy_refusals` |
| **Exportación** a un archivo nuevo, que nunca se sobrescribe. MCL no envía nada a ningún lado. | `test_export_never_overwrites_and_delete_is_physical` |
| **Exportación completa (F05-004-R1, hallazgo F-12):** antes exportaba como mucho los 500 eventos más recientes sin avisar. Con 520 eventos se perdían los 20 más antiguos, y `summary` decía 500. Detalle en la nota siguiente. | `tests/test_experience_export.py` |
| **Borrado físico:** `VACUUM` y diario sin WAL. El texto borrado no queda en el archivo. | mismo |
| **Separación:** se niega a escribir en un catálogo o en otra base; ni el núcleo, ni el MCP, ni `mcl_library` importan la memoria | `test_store_is_never_a_catalog`, `test_catalog_packages_do_not_import_memory` |
| **Rechazo por cabecera (F05-004-R1, hallazgo F-09):** antes de que SQLite abra un archivo existente se leen sus primeros 100 bytes. Se rechazan con `ExperienceError`, sin crear `-wal` ni `-shm` junto al archivo, los que no son SQLite y las bases en modo WAL (catálogos y bibliotecas lo son; los almacenes de experiencia usan `journal_mode=DELETE`). Es la misma regla de `ProjectsStore`. Un archivo vacío sigue siendo un almacén nuevo. | `tests/test_header_refusal.py` |

**Eventos:** `considered`, `selected`, `authorization_granted`, `authorization_revoked`, `installed_verified`, `used`, `outcome` y `error`.

Cada evento registra:
- id propio y hora UTC;
- proyecto e id de la observación;
- versión de la capacidad (commit, *hash* o versión), si se conoce;
- `dataset_token`;
- actor (`user` o `agent`);
- autorización;
- resultado (`helped`, `partial`, `not_helped` o `unknown`);
- tipo de evidencia (`test_passed`, `measured`, `user_statement`, `agent_assessment` o `none`);
- una nota opcional.

`summary` cuenta los eventos por versión y aclara que **un conteo no prueba calidad**, y que la experiencia con una versión no se traslada a otra.

**Exportación, listado y resumen desde F05-004-R1 (F-12):**

- **Exportación completa:**
  - exporta **todos** los eventos, del más antiguo al más reciente;
  - lee por páginas de 500 en orden total (`id`, único, incluso con horas repetidas) **dentro de una sola transacción de lectura**, así que el archivo es una instantánea coherente;
  - un escritor concurrente espera a que termine o recibe `database is locked`;
  - la memoria queda acotada a una página;
  - el archivo se crea en modo exclusivo, nunca a través de un enlace, y se borra si algo falla;
  - **desde F05-004-R1.1 (GPT-R1-05, `tests/test_experience_export_publish.py`), el nombre final solo aparece cuando la exportación está completa, cerrada y verificada:**
    - los eventos se escriben en un temporal propio (`.<nombre>.mcl-export-<aleatorio>.tmp`, creado en exclusiva en la misma carpeta, que debe ser un directorio real sin enlace ni *junction* en el camino), calculando el SHA-256 de lo escrito;
    - después se relee: mismo SHA-256, una línea por evento más la cabecera y el cierre, y el cierre de una exportación completa con su conteo;
    - solo entonces recibe el nombre final mediante enlace duro, o un renombrado en Windows; nunca reemplaza un archivo y se comprueba que el nombre final es el archivo verificado;
    - ante un fallo se borra solo ese temporal (mismo `st_dev`/`st_ino`). Antes, el archivo se escribía directamente con el nombre final: era visible a medias mientras se escribía, y una terminación abrupta dejaba un JSON truncado con ese nombre;
    - una terminación abrupta puede dejar el temporal oculto, **nunca** un archivo parcial con el nombre final;
    - visibilidad atómica no es durabilidad: no se promete nada ante un corte de energía;
    - el formato (`mcl-experience-export/2`) y la salida de la CLI no cambian; `warnings` aparece solo si no se pudo limpiar el temporal tras publicar;
  - formato versionado `mcl-experience-export/2`, que añade `export_format`, `order`, `count` y `complete: true`; la versión `/1` no tenía esas claves;
  - el resultado devuelve `exported`, `total` y `complete`.
- **Resumen:** `summary` cuenta con SQL **todos** los eventos.
- **Listado:**
  - `list` muestra como mucho 500 eventos por página, por diseño, y dice `total`, `truncated` y `next_before_id`;
  - con `--before-id` se continúa sin repetir ni saltar eventos que existían al empezar;
  - los eventos registrados después tienen ids mayores y no se mezclan en un listado ya empezado.
- **Sin cambios:** consentimiento y telemetría (no hay ninguna).

## Reutilizar, comprobar y borrar (S01, `tests/test_s01_core_experience.py`)

El contrato `mcl-experience/0.1` y el formato de exportación no cambian.

```
python -B -m mcl_experience --store F recall [--project P] [--obs ID [--version V]] [--limit N]
python -B -m mcl_experience --store F verify-export EXPORT
python -B -m mcl_experience --store F delete (--project P | --all) --yes
```

- **`recall`** resume lo registrado por capacidad y versión, de lo más reciente a lo más antiguo:
  - `demonstrated` cuenta solo los resultados con `test_passed` o `measured`; `declared` cuenta declaraciones, juicios y resultados sin evidencia, y nunca se suma al anterior;
  - con `--version`, cada entrada dice si es de esa versión (`same_version`), de otra o de una desconocida;
  - no es una clasificación ni una recomendación, y no imprime las notas (están en `list`).
- **`verify-export`** comprueba que un archivo exportado está completo y dentro del contrato, y lo compara con el almacén. `covers_store: true` significa que el archivo tiene todo lo que el almacén guarda ahora de ese proyecto: es lo que conviene saber antes de borrar. No prueba quién escribió el archivo.
- **`delete`** sin `--yes` dice cuántos eventos se irían. Con `--yes`, vuelve a abrir el archivo y comprueba el resultado (`verified` y `check`): cero eventos y consentimientos del proyecto, cero páginas libres y los demás proyectos intactos.

**Defectos corregidos (cada uno con una prueba que fallaba antes):**

- **Escritura sin consentimiento en un archivo vacío:** `status`, `list`, `record` y las demás operaciones creaban el esquema en un archivo vacío existente. Ahora solo `enable` crea el almacén.
- **Consentimiento retirado a mitad de un registro:** la comprobación y la escritura eran dos transacciones, y un evento podía guardarse después de que `disable` hubiera respondido. Ahora son una sola.
- **Texto borrado que seguía en el archivo si `VACUUM` no corría** (disco lleno, archivo en uso): además, el comando terminaba con un *traceback*. Todas las conexiones usan ahora `secure_delete`, y el comando pide repetirse. Un almacén escrito antes de S01 puede conservar restos en su espacio libre hasta que un borrado termine con `VACUUM`.
- **Almacén en uso:** el comando terminaba con un *traceback*; ahora responde `UNAVAILABLE`.
- **Base ajena tomada por un almacén** (revisión de TRUST): bastaban dos tablas llamadas `events` y `projects`, y `delete --all` las vaciaba. Ahora se comprueban las columnas, el contrato y que no haya disparadores antes de abrir para escribir. Un contrato posterior se rechaza.
- **Claves y rutas en las notas** (revisión de TRUST): se aceptaban formas comunes de clave sin separador y rutas como `D:/…`. Ahora se rechazan, y también cualquier cadena de 32 caracteres o más que mezcle letras y dígitos; un *commit* o un *hash* va en `capability_version`. La regla solo se aplica al registrar: lo guardado antes se puede leer, comprobar y borrar.
- **Auxiliares en espera junto a un almacén nuevo:** SQLite borraba sin avisar un `-journal` o `-wal` de otra vida de ese nombre. Ahora `enable` se niega y no lo toca.
- **Escritura interrumpida** (revisión de TRUST): si el proceso moría a mitad de una escritura, el almacén no volvía a abrirse y el comando pedía repetir más tarde, lo que no servía. Ahora el siguiente comando lo recupera como estaba antes de esa escritura. Primero lo reconoce en una copia temporal privada, que borra al terminar (si el proceso muere mientras se comprueba, esa copia queda en la carpeta temporal del usuario, `mcl-*`, con las notas legibles; hay que borrarla a mano); un archivo ajeno no se toca.
- **Varios `enable` a la vez sobre un almacén nuevo:** algunos fallaban con un error interno. Ahora todos terminan bien.

## Defecto encontrado en la propuesta de F05-001

`CHECK (kind <> 'used' OR authorized_by_user = 1)` **no** bloquea un `used` con `authorized_by_user` NULL, porque SQLite da por aprobado un `CHECK` cuyo resultado es NULL.

Corregido con `coalesce(authorized_by_user, 0) = 1` y una validación en Python. Una prueba verifica el `CHECK` directamente en SQL.

## Pendiente (bloque D)

- **Búsquedas realizadas o sin resultados (D2):** no se registran todavía, porque guardar consultas es el mayor riesgo de privacidad. Requiere decidir si se guarda solo el recuento o también términos, con consentimiento aparte.
- **Retención automática por días (D3)** y **vista previa en la GUI**.
- **Lectura para agentes (D4):** necesitaría un contrato versionado y una evaluación de privacidad antes de exponerse por MCP. Mientras tanto, `summary` y `export` desde la CLI.
- **Paquete de contribución comunitaria (D5).**
- **Segunda sesión controlada** que recupere experiencia (DoD D).
- **Reimportar una exportación:** no existe. Hace falta decidir con qué consentimiento entran eventos ajenos a un almacén y qué pasa si sus ids chocan.
