# Intercambio `mcl-exchange/0.1`, historial de versiones y copias de seguridad (F05-003)

**Estado:** implementado y probado (`tests/test_exchange.py`, 9 pruebas; desde F05-004-R1 también `tests/test_backup_identity.py`). Se usa con el CLI `python -B -m mcl_library`. No toca el contrato del núcleo (0.4) ni el MCP.

## 1. Intercambio

```
python -B -m mcl_library export LIBRARY OUT_DIR
python -B -m mcl_library import-exchange DIR --library LIBRARY                  # vista previa, no escribe
python -B -m mcl_library import-exchange DIR --library LIBRARY --apply --plan-sha SHA
```

**Formato.** El directorio contiene dos archivos:
- `records.jsonl.gz`: un registro JSON por línea, con campos fijos.
- `manifest.json`: esquema, número de registros, sha256 del contenido descomprimido y sha256 del `.gz`.

**Exportación:**
- La exportación se escribe en un directorio temporal `.partial-*`. Al terminar se renombra de forma atómica, y el manifiesto se escribe al final.
- Una exportación interrumpida nunca parece completa.
- Nunca sobrescribe un directorio existente.
- **Solo se exporta el *snapshot* `local`**, es decir, lo que importó el usuario. Los *snapshots* de investigación contienen texto de terceros cuya redistribución no se ha revisado y no se exportan (hay una prueba que lo comprueba).
- Cada registro conserva la licencia **declarada** por su fuente, que no está verificada. El manifiesto lo advierte.

**La importación trata el intercambio como no confiable:**
- **Límites de tamaño:** manifiesto, `.gz`, contenido descomprimido (protege contra bombas de descompresión), cada línea y número de registros.
- **JSON estricto (desde F05-004-R1, hallazgo F-13, `tests/test_exchange_parser.py`):** el manifiesto y cada línea se analizan con `strict_loads`.
  - Cada línea se lee con un límite de bytes antes de analizarla.
  - La profundidad (máximo 16) se mide **antes** de analizar y fuera de las cadenas, respetando comillas y escapes.
  - Se rechazan las claves repetidas en cualquier nivel, `NaN`, `Infinity` y los números que desbordan a infinito.
  - Un registro inválido se rechaza con un código fijo (`NOT_JSON`, `JSON_TOO_DEEP`, `DUPLICATE_KEY`, `NON_FINITE_NUMBER` o `INVALID_UNICODE`), sin repetir su texto, y el análisis sigue con la línea siguiente. Antes, un registro muy anidado abortaba todo el análisis (`RecursionError`) y una clave repetida se aceptaba con el último valor.
  - **Unicode (F05-004-R1.1, GPT-R1-04, `tests/test_exchange_unicode.py`):** un escape JSON de un sustituto UTF-16 aislado (`\uD800`…`\uDFFF` sin su par), en cualquier clave o valor, rechaza ese registro con `INVALID_UNICODE`. Antes, en `original_key` hacía fallar toda la vista previa con un error sin tipo; en `name`, `summary` o `license` el registro entraba en el plan y `--apply` fallaba, con lo que se perdía el lote entero. Los pares válidos (`\uD83D\uDE00`) y el UTF-8 directo (texto multilingüe, caracteres suplementarios) se aceptan y se guardan sin cambios.
  - El informe incluye `rejected_by_reason`.
- **Integridad:** el hash del `.gz`, el hash del contenido y el conteo deben coincidir con el manifiesto. Si no coinciden, se rechaza el intercambio completo. Integridad **no** es autenticidad: el informe lo dice en `authenticity` (`NOT_VERIFIED`).
- **Cada registro se valida:**
  - campos exactos;
  - tipos;
  - `original_key` con prefijo `local:`;
  - hashes hexadecimales;
  - `source_id` recalculado a partir de `original_key` y el hash del paquete;
  - rutas relativas sin `..` ni unidad;
  - señales que coinciden con `static:<nombre>`;
  - fecha ISO;
  - sin duplicados.
- **Rechazos:** los registros rechazados se reportan con su motivo, igual que en la importación de directorios.
- **Texto:** se limpia con las mismas reglas del importador (caracteres de control, bidi y anchura cero).
- **Señales:** se guardan como **declaradas por quien exportó**. La columna `inspection` registra `exchange:mcl-exchange/0.1`, `signals_declared_by_exporter` y `package_not_rescanned`. MCL no vuelve a analizar el paquete, porque solo recibe metadatos.
- **Vista previa obligatoria:** `--plan-sha` evita aplicar un intercambio que cambió después de la vista previa. Desde F05-004-R1 (hallazgo F-11, `tests/test_cli_plan_sha.py`):
  - **Es obligatorio** con `--apply`, tanto aquí como en `import`. Antes era opcional en la CLI, aunque `LibraryService` ya lo exigía.
  - Sin él, la salida es `REFUSED` con `reason: PLAN_SHA_REQUIRED`. También existen `PLAN_SHA_FORMAT` (64 hexadecimales en minúscula), `PLAN_SHA_DUPLICATE` (`--plan-sha` repetido) y `PLAN_SHA_MISMATCH`.
  - **El plan cubre todo lo que se escribe** (formato `mcl-plan/2`): id, clave original, ruta, nombre, resumen, licencia, referencia declarada, señales, *hashes* y bytes de cada registro aceptado, más los rechazos que se registran.
    - Antes solo cubría `(source_id, package_sha256)`. Un intercambio con nombres, resúmenes, licencias, señales o rutas editados, y con los *hashes* del manifiesto rehechos, coincidía con la vista previa y se aplicaba.
  - `apply` recalcula el plan **sobre el mismo informe que escribe** justo antes de escribir. Lo que se escribe es lo que se comprobó.
  - La escritura sigue siendo una sola transacción: un fallo a mitad no deja filas.
  - **Nota de migración:**
    - los *scripts* que llamaban `--apply` sin `--plan-sha` ahora reciben `REFUSED`;
    - un `plan_sha256` obtenido con una versión anterior ya no coincide, porque cambió la fórmula: hay que repetir la vista previa;
    - el contrato del MCP no cambia.
- **Idempotencia:** reimportar el mismo intercambio no inserta nada (`already_present`).
- **Reversible:** se puede deshacer con `remove-batch` (prefijo `exchange-`).

## 2. Historial de versiones de un lugar

```
python -B -m mcl_library versions ORIGINAL_KEY|mcl:obs:local:L-… --library LIBRARY
```

- Muestra todas las versiones observadas de un mismo `original_key`, de la más antigua a la más reciente.
- En cada versión, `changed` indica qué cambió respecto de la anterior: `content`, `declared_ref`, `license`, `signals`, `name` o `description`.
- **Un cambio no es una mejora**, y las señales de una versión no se trasladan a otra.
- Es la base de datos de lo que después mostrará «Evolución» en la GUI. No genera juicios.

**Diferencias entre dos versiones (S01, `tests/test_s01_core_diff.py`):**

```
python -B -m mcl_library diff ORIGINAL_KEY --library LIBRARY            # el último cambio de ese lugar
python -B -m mcl_library diff ID --library LIBRARY                      # el cambio que llevó a esa versión
python -B -m mcl_library diff ID_DESDE ID_HASTA --library LIBRARY       # dos versiones del mismo lugar
```

- Dice qué cambió, si cambió `SKILL.md` u otro archivo del paquete, la versión declarada y qué señales aparecieron o desaparecieron.
- Los nombres, las licencias y las descripciones son texto de terceros: solo salen dentro de `untrusted`, limpios y con sus señales de inyección. La descripción se compara palabra por palabra, con un límite de trabajo; si se supera, `description_changes_exact` es `false` y el tramo distinto sale como un solo bloque.
- **MCL guarda *hashes*, no los archivos**, así que no puede mostrar líneas de código. El informe lo dice en `note`.
- Dos lugares distintos nunca se comparan, aunque tengan el mismo nombre.
- El orden es el de importación en esta biblioteca. Si un lugar vuelve a un contenido anterior, la importación lo da por presente y el historial no registra ese regreso.
- Solo lectura y sin dejar auxiliares junto a la biblioteca.
- **Volver a la versión anterior:** `to.batch` dice qué importación trajo el cambio, y `remove-batch LOTE --library LIBRARY --yes` la deshace. Retira **todo** lo que trajo ese lote, no solo un lugar, y también su historial y su texto en el archivo. No toca las carpetas de origen ni nada instalado en un agente. Para conservar esa versión, conviene hacer antes un `backup`.

## 3. Copia de seguridad verificada

```
python -B -m mcl_library backup LIBRARY DEST
```

Desde F05-004-R1 (hallazgo F-08, `tests/test_backup_identity.py`):

1. **Valida antes de crear nada.**
   - La biblioteca debe ser un archivo regular (no se siguen enlaces) con cabecera SQLite.
   - Debe pasar `integrity_check`, tener un libro de migraciones coherente y ser **compatible con el perfil MCL de su versión** (desde F05-004-R1.1, GPT-R1-02, `tests/test_profile_identity.py`). Antes bastaba con que existieran tablas llamadas `observations` y `source_files`, y una base ajena con esos dos nombres se respaldaba como `verified: true`.
   - Un archivo que no es SQLite, una base vacía o ajena y una biblioteca truncada se rechazan sin crear ningún archivo.
   - **Perfil MCL:** se **deriva** del SQL propio y versionado de MCL (`code/001.sql` para la versión 1, más las migraciones `code/migrations/` hasta la versión del archivo), ejecutado en una base privada en memoria. Del archivo inspeccionado solo se leen PRAGMA de esquema; nunca se ejecuta SQL guardado en él. Cada tabla, tabla virtual y tabla *shadow* del perfil debe existir con el mismo tipo (una vista no cuenta), `WITHOUT ROWID`, columnas (nombre, afinidad, `NOT NULL`, posición en la clave primaria, ocultas), alias de `rowid`, restricciones `UNIQUE`/`PRIMARY KEY`, claves foráneas e índices con nombre. Se toleran objetos adicionales, salvo los disparadores (*triggers*): desde S01 se rechazan, porque cambiarían lo que se escribe después. **No** se comparan las restricciones `CHECK` ni el texto de las condiciones de índices parciales. Una versión que esta instalación no conoce se rechaza (`UNKNOWN_VERSION`), no se adivina.
   - **`application_id`:** debe valer 0, como en el perfil derivado. Ningún código de MCL lo ha fijado nunca (`git log -S application_id`), así que los almacenes creados por MCL valen 0. Es una inferencia sobre el código: el valor del catálogo real **no se comprobó** (no se accede a él en esta etapa).
   - **Cuatro cosas distintas:** integridad de SQLite (`integrity_check`), identidad lógica (`db_identity.identity`), compatibilidad con un perfil MCL y autenticidad. Ninguna de las tres primeras demuestra la cuarta.
   - **Límite medido:** `PRAGMA table_list`, igual que el `integrity_check` que ya se ejecutaba, conecta el módulo FTS5 integrado de SQLite, y este ejecuta su propia consulta fija sobre `search_fts_config`. Es código compilado de SQLite, no SQL tomado del archivo.
2. **El destino no puede existir.** Se comprueba con `lstat`, así que un enlace colgante, la propia biblioteca o un alias suyo (otra grafía o un enlace duro) cuentan como existentes. Su carpeta debe ser un directorio real, sin enlace simbólico ni *junction* en el camino.
3. **Instantánea coherente.** Una transacción de lectura sobre la biblioteca fija la instantánea, y de ella salen tanto la identidad lógica como la copia de páginas (API de *backup* de SQLite). Incluye los marcos WAL pendientes, es decir, lo que ve un lector.
4. **Temporal exclusivo.** La copia se escribe en un temporal con nombre impredecible (`O_EXCL`) en la misma carpeta y se pasa a `journal_mode=DELETE`. Después se **reabre en solo lectura**, y su identidad debe coincidir con la de la biblioteca:
   - esquema;
   - `user_version`;
   - filas por tabla;
   - *digest* canónico del contenido, con el tipo de cada valor y leído en *streaming* (`code/db_identity.py`).

   La copia también debe pasar por sí misma la comprobación de perfil. Una copia vacía o distinta no se publica.
5. **Publica sin sobrescribir nunca.** Usa un enlace duro, que falla si el destino existe; en Windows, sin enlaces duros, un renombrado que también falla. **Nunca** usa `os.replace`. Después comprueba que el nombre final es el archivo verificado (mismo `st_dev`/`st_ino`).
6. **Ante cualquier fallo** borra solo lo que **demostradamente** creó (desde F05-004-R1.1, GPT-R1-03, `tests/test_backup_temp_ownership.py`):
   - el temporal se crea con `O_EXCL`, y su identidad (`st_dev`/`st_ino`) se toma del descriptor abierto; solo se borra si sigue siendo ese mismo archivo;
   - un nombre cuyo archivo o cuyo auxiliar SQLite (`-journal`, `-wal`, `-shm`) ya existe se descarta sin abrirlo ni borrarlo; se prueban hasta 8 nombres;
   - los auxiliares SQLite **nunca** se borran por nombre, porque crear el principal en exclusiva no prueba quién los creó; si quedan, se informan como «left in place».

   Antes, si el nombre temporal ya existía, se borraban ese archivo ajeno y sus auxiliares.
7. **Resultado:** conserva `backup`, `sha256`, `integrity_check` y `restore`, y añade `verified`, `identity`, `verification` y `warnings`. Los rechazos siguen siendo `ExchangeError`, de modo que el servicio responde `REFUSED`.
8. **Restaurar:** con `restore` (§3.1). MCL nunca reemplaza una biblioteca existente.
9. **Auxiliares en espera (corregido en S01):** si junto al destino hay un `-wal`, `-shm` o `-journal` de otra vida de ese nombre, el respaldo se rechaza. Antes se publicaba con `verified: true` y, al abrirlo, SQLite aplicaba el auxiliar viejo: con un `-wal`, el respaldo mostraba filas que la biblioteca no tenía; con un `-journal`, quedaba dañado (`integrity_check` fallaba). `init` ya rechazaba un `-wal`; con un `-journal` en espera creaba una biblioteca correcta, pero SQLite borraba ese archivo sin avisar. Ahora también lo rechaza. En Windows también se rechaza un nombre con `:`, que escondería el archivo dentro de otro.

**Límites:**

- No protege frente a otro proceso hostil del mismo usuario que cambie rutas entre la comprobación y el uso.
- No promete durabilidad ante un corte de energía.
- Lee la biblioteca dos veces (verificación y copia), con un costo proporcional a su tamaño.
- Un *hash* no es autenticidad.
- `code/backup_db.py` (respaldo gzip de una base cerrada) compartía dos defectos y se corrigió en R1: escribía a través de un enlace colgante y dejaba un `.gz` parcial si fallaba a mitad. `code/restore_db.py` no cambió.
- **Riesgo vecino, no corregido (F05-004-R1.1):** si el proceso de `code/backup_db.py` termina de forma abrupta (no por una excepción), puede quedar un `.gz` parcial con el nombre final. Se considera recuperable: según la lectura de `code/restore_db.py` (no se probó en esta etapa), un `.gz` truncado falla al descomprimirse (`EOFError` de `gzip`) o no coincide con el SHA-256 esperado, y la salida queda apartada como `.unverified`; basta con borrar el `.gz` parcial y repetir el respaldo.

### 3.1 Restauración (S01, `tests/test_s01_core_restore.py`)

```
python -B -m mcl_library restore BACKUP NEW_LIBRARY [--sha256 SHA]
```

1. **El respaldo se comprueba primero.** Debe ser un archivo regular, sin enlace, con cabecera SQLite y sin `-wal` ni `-journal` con contenido. Debe pasar `integrity_check`, tener un libro de migraciones coherente, el perfil MCL de su versión y ninguna referencia rota (`foreign_key_check`, como `code/restore_db.py`). Con `--sha256`, además, debe ser el que imprimió `backup`. Se lee sin escribir en él ni a su lado.
2. **El destino es siempre un nombre nuevo**, con las mismas reglas que el respaldo: carpeta real, sin enlaces en el camino y sin auxiliares en espera.
3. **La copia se verifica cerrada.** Va a un temporal exclusivo en la misma carpeta, se convierte a WAL como toda biblioteca y se compara su identidad lógica con la del respaldo.
4. **Se publica sin reemplazar nada.** Si el respaldo cambió mientras se leía, no se publica.

- Ante un fallo solo se borra el temporal propio. Una terminación abrupta puede dejar el temporal oculto `.<nombre>.mcl-restore-*.tmp`, nunca una biblioteca parcial con el nombre final. Probado terminando el proceso antes y después de cada fase.
- Un respaldo de un esquema anterior se restaura tal cual y avisa de `update-plan`.
- Un `.gz` de `code/backup_db.py` se convierte antes con `code/restore_db.py`.
- **Límites:** los mismos del respaldo (otro proceso hostil del mismo usuario, corte de energía, autenticidad). Probado solo sobre *fixtures* sintéticos; no se restauró una instalación real ni se probó en otro equipo.

## 4. Límites conocidos

- El tamaño por paquete no se exporta porque no se guarda por separado.
- Las firmas y la autenticidad de quien exporta **no** existen en 0.1. El hash protege contra la corrupción, no contra la suplantación: cualquiera puede generar un intercambio válido.
- La desinstalación guiada (quitar la biblioteca y la memoria del usuario) sigue pendiente, porque implica borrar archivos del usuario. Se diseñará con confirmación explícita.
