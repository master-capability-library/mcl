# F05-005: autorización, plan de instalación y Manager por proyecto

Estado: **implementado y probado solo sobre *fixtures* sintéticos.** Nada aquí instala en un destino real, ninguna superficie emite un permiso ejecutable y el núcleo de ejecución no está activado. La decisión de diseño y sus límites están en `docs/ADR-AUTH-001_AUTORIZACION_E_INSTALACION.md` (candidato, pendiente de aceptación del fundador); este documento describe el código de `mcl_services/` tal como quedó.

**2026-12-12:** integrado en `main` (`f6ee23a`) como **prototipo desactivado**; decisiones aceptadas en `docs/STABLE_RELEASE_PLAN.md` §2.3. El ADR sigue candidato para uso real y las instalaciones reales siguen desactivadas.

No probado contra el catálogo real, sin GUI, sin red. G2, R08 y R16 **no** se cierran con este incremento.

## 1. Qué hay y qué no hay

| Pieza | Estado | Dónde |
|---|---|---|
| Almacén de proyectos `mcl-projects/0.2` y migración explícita desde 0.1 | Implementado y probado (*fixtures*) | `projects_store.py`, `store_migration.py` |
| Autorizaciones 0.1 como registros `LEGACY_DECLARED_NON_EXECUTABLE` | Implementado y probado | `projects.py` |
| Plan `mcl-install-plan/1` (canónico, con *hash*) | Implementado y probado | `install_plan.py`, `pathrules.py` |
| Resolvedor de paquetes (bytes releídos, cotejados con la biblioteca) | Implementado y probado | `packages.py` |
| Verificador de árbol (compartido por el modo manual y por el ejecutor) | Implementado y probado | `verify.py`, `fsguard.py` |
| Manager: comparación, vista previa, plan, revisión declarada, verificación manual, estado e historial | Implementado y probado | `manager.py` |
| Núcleo interno de ejecución (autoridad efímera, copia, diario, recuperación) | Prototipo, **solo lo construyen las pruebas** | `mcl_services/_executor/` |
| Emisión de *grants* | **No existe en producción.** Solo en `tests/f05_005_support.py` | — |
| Instalación sobre destinos reales, desinstalación, actualización, GUI | No implementado | — |

Dos recorridos demuestran la arquitectura con **el mismo** contrato de plan, el mismo resolvedor y el mismo verificador:

- **M1 (manual):** MCL planifica y verifica; la persona copia por su cuenta. `tests/test_manager_m1.py`.
- **M2 (ejecutor de *fixture*):** un *grant* emitido por una autoridad de prueba se consume una vez, se copia a una raíz sintética, se verifica y se recupera tras fallos. `tests/test_executor_m2.py`, `tests/test_executor_recovery.py`.

## 2. Conceptos que no se mezclan

| Concepto | Registro | Qué **no** es |
|---|---|---|
| Recomendación o propuesta | candidatura `proposed` | Una selección |
| Selección declarada | candidatura `selected` | Una revisión ni un permiso |
| Plan | fila `plans`, inmutable, con `plan_sha256` | Una credencial ni un consentimiento |
| Revisión declarada de un plan exacto | fila `plan_reviews` | Una auditoría ni una identidad autenticada |
| *Grant* | fila `grants` **y** registro vivo en memoria | Una fila sola no concede nada |
| Ejecución | fila `executions` + diario | Una instalación verificada |
| Observación de instalación | fila `install_observations`, fechada | El estado presente del destino |
| Revocación | cierre terminal del *grant* | Una desinstalación |

Estados por entidad, transiciones e invariantes I1 a I7: ADR, sección 5. Resumen de lo que más importa al integrar:

- Rechazar, retirar o eliminar la candidatura, archivar o borrar el proyecto y sustituir el plan **invalidan en la misma transacción** los *grants* vivos y piden cancelar las ejecuciones no comprometidas. El resultado de la operación lo dice en `invalidated`.
- Revocar funciona con el proyecto archivado. `consumed`, `revoked` y `expired` son terminales: ni el reloj, ni volver a seleccionar, ni desarchivar los reabren. Tampoco una restauración declarada con `store adopt-restored`. Una copia vieja del archivo repuesta a mano sí los trae de vuelta.
- Revocar no borra bytes instalados. Archivar no desinstala. Una verificación positiva no autoriza nada.
- Un proyecto borrado deja una lápida: su identificador no se reutiliza.

## 3. Almacén `mcl-projects/0.2`

Archivo SQLite separado del catálogo y de la biblioteca. Tablas: `meta`, `projects`, `project_tombstones`, `candidates`, `legacy_authorizations`, `plans`, `plan_reviews`, `grants`, `executions`, `exec_journal`, `install_observations`, `history`.

### Apertura (falla cerrada)

| Situación | Resultado |
|---|---|
| Contrato 0.1 | `REFUSED`, razón `STORE_MIGRATION_REQUIRED` (también para leer) |
| Versión de esquema desconocida | `REFUSED`, `STORE_VERSION_UNSUPPORTED` |
| Candidato 0.2 anterior a F05-005-R1 (sin `meta.schema_revision = '2'` o con un diario que no admite `dir_created`) | `REFUSED`, `STORE_VERSION_UNSUPPORTED`; `store status` lo informa como `superseded_candidate`; `store migrate` no lo modifica |
| Generación mal formada o clave foránea rota | `REFUSED`, `STORE_INTEGRITY` |
| Un disparador que MCL no escribió, o una tabla, un índice o un disparador de MCL que falta o tiene otro texto (S02) | `REFUSED`, `STORE_INTEGRITY`. Otros objetos agregados, como un índice, una vista o las tablas de `ANALYZE`, no lo impiden |
| Una escritura anterior quedó a medias (proceso terminado, corte de energía) y sigue su `-journal` | Se recupera sola: el archivo vuelve a como estaba antes de esa escritura. `store status` no cambia nada y responde `REFUSED`, `STORE_INTERRUPTED_WRITE`. Antes de recuperarlo se comprueba en una copia temporal privada, que se borra al terminar (si el proceso muere mientras se comprueba, queda en la carpeta temporal del usuario, `mcl-*`, y hay que borrarla a mano); un archivo que no es un almacén conserva sus bytes y su `-journal` |
| El almacén no existe, pero hay un `-journal`, `-wal` o `-shm` con su nombre | `REFUSED`: SQLite borraría ese archivo al crear el almacén |
| Almacén nuevo con `:` en el nombre, en Windows | `REFUSED`: quedaría oculto dentro de otro archivo |

Ninguna lectura migra. Las invariantes entre entidades no se evalúan en cada apertura: las informa `store status`.

### Mantenimiento explícito

| Orden | Qué hace |
|---|---|
| `store status` | Solo lectura: clase del archivo (`absent`, `empty`, `v1`, `current`), contrato, recuentos, filas de *grant* vivas, ejecuciones abiertas, violaciones de invariantes |
| `store migrate` | 0.1 → 0.2 en **una** transacción. Copia proyectos, candidaturas e historial sin cambios; cada autorización pasa a registro legado con su estado. **No crea *grants*, planes, ejecuciones ni observaciones.** Verifica fila por fila antes de confirmar. Idempotente. Un fallo deja el archivo como estaba |
| `store adopt-restored --yes` | Para después de reponer el archivo desde una copia: cambia la generación, cierra toda fila `issued` y marca `recovery_required` las ejecuciones sin terminar. Solo quita autoridad |

Límite: MCL **no detecta por sí mismo** que alguien sustituyó el archivo. `adopt-restored` es un acto de quien restaura (ADR, secciones 7 y 13).

Antes de migrar un almacén propio conviene copiarlo: la migración es atómica, pero no hay vuelta automática a 0.1. Esa copia guarda también lo que después borres, rechaces o revoques: bórrala cuando ya no la necesites. Si la repones, ejecuta `store adopt-restored` y revisa las decisiones, los proyectos y las autorizaciones heredadas: esa orden solo cierra permisos de instalación.

## 4. API tipada

Mismo modelo de errores que `docs/F05_004_SERVICES.md` (`ServiceError` con `code`, `reason`, `field`). Los rechazos de política llevan una razón estable (`reason`), no texto libre.

### `ProjectService(store_path, catalog=None, now=None, on_invalidate=None)`

Cambios respecto a F05-004:

- `propose_authorization` y `grant_authorization` responden siempre `REFUSED` (`LEGACY_AUTHORIZATION_API_RETIRED`), con cualquier actor.
- `revoke_authorization` y `expire_authorization` siguen operando sobre registros legados, también con el proyecto archivado.
- `revoke_grant(project_id, grant_id, actor)`: cierra una fila de *grant*. Idempotente sobre terminales.
- El DTO de candidatura cambia `authorizations` por `legacy_authorizations` (cada una con `executable: false` y `legacy_class`) y `reason` por `untrusted.reason`.
- `delete_project` devuelve los recuentos de lo retirado (`candidates`, `legacy_authorizations`, `plans`, `grant_rows`, `install_observations`).
- Las operaciones que reducen autoridad devuelven `invalidated` y `authority_notified`.

### `ManagerService(store_path, catalog, now, content_roots, target_roots, on_invalidate)`

`content_roots` y `target_roots` son mapas `etiqueta → carpeta` que **inyecta quien compone**. No hay valores por omisión, variables de entorno ni opciones de CLI que los fijen: sin raíces, no hay plan.

| Operación | Escribe | Qué devuelve |
|---|---|---|
| `view(project_id, limit, offset)` | No | DTO del proyecto: por candidatura, plan vigente, última observación, registros de *grant*, ejecuciones abiertas y **acciones** con razón |
| `compare(project_id, candidate_ids)` | No | Candidaturas lado a lado con sus fuentes; el nombre del catálogo va bajo `untrusted_catalog` |
| `preview_plan(project_id, candidate_id, root_id, relative_dir)` | No | El plan que se construiría, su `plan_sha256`, el estado del destino en ese momento y avisos |
| `build_plan(…, expected_plan_sha256, actor)` | Sí | Guarda el plan **si** su *hash* es el de la vista previa (`PLAN_CHANGED_SINCE_PREVIEW` si no). Sustituye al vigente e invalida lo que dependía de él |
| `declare_plan_review(project_id, plan_id, plan_sha256, actor)` | Sí | Revisión **declarada** de ese plan exacto. `authenticated: false`, `grant_issued: false` |
| `verify_install(project_id, plan_id, actor)` | Sí (una observación) | Compara el destino con el plan. No crea, copia, repara ni borra nada en el destino |
| `install_status`, `install_history`, `list_plans`, `get_plan`, `list_grants`, `list_executions` | No | Lecturas paginadas (50 por omisión, 200 máximo) |

Resultados de una verificación: `VERIFIED`, `MISMATCH` (con recuentos exactos de `missing`, `extra`, `changed`, `type` y hasta 50 diferencias) y `NOT_ACCESSIBLE`. `drift: true` significa que ese plan se verificó alguna vez y ahora no coincide. `state_now` es siempre `NOT_CHECKED`: una observación es un hecho fechado, no el presente.

### Acciones del DTO

Cada candidatura lleva `actions`, calculadas a partir de precondiciones evaluadas, nunca de texto:

```
preview_plan · build_plan · declare_plan_review · verify_install · revoke_grant
install   → { allowed: false, reason: "NO_EXECUTOR_IN_THIS_COMPOSITION" }
uninstall → { allowed: false, reason: "NOT_IMPLEMENTED" }
```

`view.composition.executor` vale `absent`. Una superficie (Desktop, Living Library) debe pintar a partir de `allowed` y `reason`; no debe deducir capacidades de un texto, de un registro legado ni de una observación antigua.

### Texto no confiable

Todo texto de terceros o del agente sale bajo una clave que empieza por `untrusted` (`untrusted.reason`, `untrusted_plan`, `untrusted_catalog`, nombres extra hallados en un destino). **Desde G03 S01** también en `LibraryService`: `import_preview` (`accepted[]`, `rejected[]`, `skipped[]`), `import_apply` y `versions` devolvían fuera de esas claves el nombre, la descripción, la licencia y las rutas del paquete; ahora van en `untrusted` de cada entrada, limpios y con sus señales, y un campo desconocido no sale (`tests/test_s01_trust_services.py`). Excepción acotada: `declared_version.declared_ref` se muestra fuera, pero solo como ficha corta de alfabeto cerrado; una versión que es texto libre se descarta. Los errores no repiten la entrada. Las señales heurísticas son una ayuda de lectura, **no** un control: SEC-A5-01 sigue abierto.

## 5. CLI (`python -B -m mcl_services`)

El actor de la CLI es la etiqueta fija `user`. **No autentica a nadie**: un agente con terminal puede ejecutar estas órdenes. Por eso ninguna orden emite un permiso ni instala.

| Grupo | Órdenes |
|---|---|
| `projects` | `create`, `list [--all]`, `show`, `rename`, `archive`, `unarchive`, `delete --yes [--purge-history]`, `history` |
| `candidates` | `add [--reason]`, `remove`, `list`, `review`, `compare` |
| `store` | `status`, `migrate`, `adopt-restored --yes` |
| `manager` | `view` |
| `plans` | `list [--candidate]`, `show`, `review <plan> <plan_sha256>` |
| `installs` | `status <candidate>`, `history [--plan]` |
| `grants` | `list`, `revoke` |
| `authz` | `revoke`; `propose` y `grant` existen solo para responder `REFUSED` |

Opciones: `--store` (obligatoria), `--library`, `--limit`, `--offset` y las indicadas. **No hay** opción de raíz de contenido ni de destino, así que la CLI no puede construir un plan ni verificar un destino: `preview_plan`, `build_plan` y `verify_install` solo existen en la API tipada, donde las raíces se inyectan. La CLI lee planes, declara revisiones y revoca.

## 6. Plan `mcl-install-plan/1`

Definición completa, canonicalización, límites y reglas de rutas: ADR, sección 6. En corto:

- JSON canónico; `plan_sha256 = SHA-256("MCL-INSTALL-PLAN\0mcl-install-plan/1\0" + JSON)`.
- Liga proyecto, candidatura, observación, huella del paquete, lista completa de archivos (`path`, `size`, `sha256`), raíz de destino (identidad `dev`/`ino`), carpeta relativa y `target_key`.
- Política de conflicto única: `refuse_if_exists`. No hay sobrescritura ni actualización.
- Sin marcas de tiempo. Un plan guardado nunca cambia; uno distinto crea una fila nueva y deja la anterior `superseded`.
- Solo se planifica un paquete **importado localmente** cuyos bytes, releídos ahora, reproducen la huella que registró la biblioteca. Una observación de investigación da `SOURCE_NOT_INSTALLABLE`; sin bytes, `BYTES_NOT_AVAILABLE`; si cambiaron, `SOURCE_CHANGED`.

## 7. Ejemplo sintético (M1)

Ejecutable en `tests/f05_005_walks.py::walk_m1`, con dos fuentes que publican una *skill* del mismo nombre y contenido distinto. La secuencia, con los servicios ya compuestos sobre raíces de prueba:

```python
ps.set_review_state(pid, cand, 'selected', 'user')              # selección declarada
pre = mg.preview_plan(pid, cand, 'skills', 'pdf-tools')         # no escribe nada
built = mg.build_plan(pid, cand, 'skills', 'pdf-tools', pre['plan_sha256'], 'user')
plan_id = built['plan']['id']
mg.declare_plan_review(pid, plan_id, pre['plan_sha256'], 'user')   # declarada, no autenticada
mg.verify_install(pid, plan_id, 'user')    # NOT_ACCESSIBLE / TARGET_ABSENT: todavía no hay nada
# … la persona copia la carpeta por su cuenta, fuera de MCL …
mg.verify_install(pid, plan_id, 'user')    # VERIFIED
# … alguien cambia un byte …
mg.verify_install(pid, plan_id, 'user')    # MISMATCH, drift = true
```

En todo el recorrido el almacén no contiene ninguna fila de *grant* ni de ejecución, y la verificación no cambia el destino.

M2 no tiene ejemplo de uso porque no tiene superficie: lo componen únicamente las pruebas (`tests/f05_005_walks.py::walk_m2`).

## 8. Límites conocidos

- **F-01 queda acotado, no cerrado.** Ninguna superficie de MCL emite un *grant* utilizable; un proceso de la misma cuenta puede importar módulos, editar el almacén o copiar archivos por su cuenta. No hay frontera de seguridad entre procesos del mismo usuario.
- El ejecutor solo funciona donde renombrar no reemplaza (medido en Windows/NTFS). En otra plataforma responde `BLOCKED` antes de consumir nada.
- Entre la última comprobación y el renombrado hay un intervalo que un tercero puede aprovechar; se detecta después, no se impide.
- Sin `fsync`: no se promete durabilidad ante un corte de energía.
- Una copia correcta no dice nada sobre la seguridad, la licencia o la compatibilidad del contenido.
- Lista completa y criterios de cierre: ADR, secciones 11 y 13.

## 9. Pruebas

`docs/TESTING.md`, sección F05-005.
