# Plan de desarrollo — Protección de datos personales (habeas data)

**Proyecto:** web de la Dra. Lina · **Fecha:** 2026-12-11 · **Estado:** propuesta, pendiente de aprobación
**Marco:** Ley 1581 de 2012 y Decreto 1377 de 2013 (compilado en el Decreto 1074 de 2015).

> Este plan traduce obligaciones legales a trabajo de software. **No es asesoría jurídica:** los textos (política, avisos, autorizaciones) y las decisiones marcadas con ⚖️ deben ser validados por un abogado antes del lanzamiento.

---

## 1. Diagnóstico: qué datos maneja hoy la app

| Dato | Dónde | Observación |
|---|---|---|
| Nombre, documento, celular, correo (opcional), edad | Formulario de reserva → tabla `patient` | Datos personales |
| Servicio reservado (p. ej. *Control prenatal*, *Crecimiento y desarrollo*) y médico | Tabla `appointment` | **Revela información de salud → dato sensible** (art. 5 Ley 1581) |
| Pacientes menores de edad | Se aceptan edades desde 0 años | **Datos de niños, niñas y adolescentes** (art. 7 Ley 1581): requieren autorización de su representante legal |
| IP del visitante | Límite de reservas y logs del servidor | Dato personal; necesita un plazo de conservación |
| Usuarios del panel (admin y médicos) | Tabla `user` | Datos de empleados; fuera del alcance principal |

**Ya cumple:**
- Los logs de auditoría solo guardan identificadores, sin datos personales.
- La IA (blog) no recibe datos de pacientes.
- No hay analítica ni cookies de seguimiento. `localStorage` solo se usa para la sesión del administrador, que es técnica.
- Hay control de acceso por rol y límites de peticiones.
- Un paciente existente no se modifica desde el formulario público.

**Brechas:**

| # | Brecha | Obligación |
|---|---|---|
| B1 | No se pide autorización al paciente ni se guarda prueba de ella | Autorización previa, expresa e informada, con prueba conservada (Ley 1581 art. 9; Decreto 1377) |
| B2 | No hay autorización explícita para datos sensibles de salud ni se informa que su entrega es facultativa | Ley 1581 art. 6; Decreto 1377 |
| B3 | No se piden los datos ni la autorización del representante legal de un menor | Ley 1581 art. 7; Decreto 1377 |
| B4 | No existe una Política de Tratamiento de la Información | Decreto 1377, contenido mínimo de la política |
| B5 | No hay aviso de privacidad en el punto de recolección | Decreto 1377 |
| B6 | No hay un canal para ejercer los derechos (conocer, actualizar, rectificar, suprimir, revocar, pedir prueba de la autorización) ni plazos controlados | Ley 1581 arts. 8, 14 y 15: consultas en 10 días hábiles, reclamos en 15 |
| B7 | El panel no permite ver, corregir, exportar ni suprimir los datos de un paciente | Sin esto no se pueden atender las solicitudes de B6 |
| B8 | No hay plazo de conservación ni borrado o anonimización de datos antiguos | Principio de finalidad y temporalidad |
| B9 | Copias de seguridad, logs del servidor y proveedor del VPS sin reglas de protección de datos | Principio de seguridad; transmisión a un encargado, posiblemente internacional |

---

## 2. Decisiones necesarias antes de programar

| # | Decisión | Recomendación | Quién decide |
|---|---|---|---|
| D1 | Quién es el **responsable del tratamiento** (persona natural o empresa, NIT, dirección, correo y teléfono para habeas data) | La Dra. Lina como persona natural, con un correo dedicado, p. ej. `datos@dominio` | Clienta ⚖️ |
| D2 | ¿Se puede reservar en línea **sin** autorizar el tratamiento de datos de salud? | No: el servicio elegido ya revela salud. Se informa que es facultativo y se ofrece la alternativa de agendar por teléfono | Clienta ⚖️ |
| D3 | **Plazo de conservación** de pacientes sin actividad | Configurable; propuesta: anonimizar 24 meses después de la última cita | Clienta ⚖️ |
| D4 | Autorización **opcional** para recordatorios por WhatsApp o correo | Casilla separada, desmarcada y no obligatoria | Clienta |
| D5 | **Proveedor y región del VPS** (y del correo, si se implementa el aviso del punto 3) | Proveedor con acuerdo de tratamiento de datos (DPA) y región en un país con nivel adecuado de protección según la SIC | Tú ⚖️ |
| D6 | ¿Hay que inscribir la base en el **Registro Nacional de Bases de Datos (RNBD)**? | Probablemente no para una persona natural (Decreto 090 de 2018 lo limita a sociedades y entidades por encima de un umbral de activos), pero hay que confirmarlo | Abogado ⚖️ |

---

## 3. Plan por fases

### Fase A — Documentos legales y páginas públicas (≈ 1 día de desarrollo + redacción y revisión del abogado)

**A1. Página `/privacidad` — Política de Tratamiento de la Información**
- Archivo nuevo: `frontend/app/privacidad/page.tsx`.
- Contenido mínimo:
  - identificación del responsable (D1);
  - datos que se recogen y finalidades (agendar, confirmar y recordar citas; contacto; obligaciones legales);
  - tratamiento de datos sensibles y de menores;
  - derechos del titular;
  - área responsable y procedimiento para consultas y reclamos, con sus plazos;
  - medidas de seguridad;
  - encargados y transmisiones (proveedor del VPS, proveedor de correo);
  - conservación (D3);
  - fecha de entrada en vigencia y **número de versión**.
- La versión vigente vive en una constante compartida (p. ej. `PRIVACY_POLICY_VERSION = "2026-12-v1"`) que también lee el backend (A3).

**A2. Aviso de privacidad corto**
- Componente nuevo `frontend/components/public/PrivacyNotice.tsx`: un párrafo con quién trata los datos, para qué, los derechos y un enlace a `/privacidad`. Se usa en el paso «Tus datos» de la reserva y en el formulario de solicitudes (C1).

**A3. Versión de la política en el backend**
- `Backend/app/config.py`: `PRIVACY_POLICY_VERSION` (variable de entorno con valor por defecto).
- `GET /api/v1/privacy/policy-version`: el frontend comprueba que muestra la misma versión que se va a registrar en la autorización.

**A4. Ajustes en páginas existentes**
- Pie de página (`components/public/Footer.tsx`): enlaces «Política de privacidad» y «Ejercer mis derechos».
- `app/terminos/page.tsx`:
  - la sección 3 remite a `/privacidad`;
  - la sección 4 promete cancelar con 24 horas: cambiarla a «comunícate con el consultorio» mientras no exista la cancelación en línea;
  - la sección 5 debe tener los datos de contacto reales.

**Criterios de aceptación:** la política es accesible desde todas las páginas, tiene versión y fecha visibles, y el abogado la ha aprobado.

---

### Fase B — Autorización en la reserva y prueba de la autorización (≈ 1,5 días)

**B1. Modelo `ConsentRecord`** (migración nueva)
```
consent_record
  id
  patient_id          → patient.id
  appointment_id      → appointment.id (la reserva en la que se otorgó)
  policy_version      p. ej. "2026-12-v1"
  scope_general       bool  (tratamiento de datos personales)        — obligatoria
  scope_sensitive     bool  (datos de salud)                          — obligatoria (D2)
  scope_reminders     bool  (recordatorios WhatsApp/correo)           — opcional (D4)
  granted_by          'titular' | 'representante'
  guardian_id         → legal_guardian.id (null si otorga el titular)
  ip_hash             SHA-256 de la IP con sal (prueba sin guardar la IP en claro)
  user_agent          truncado a 200 caracteres
  text_hash           hash del texto exacto de la autorización mostrado
  granted_at          UTC
  revoked_at          null hasta que se revoque
```
- Nunca se sobrescribe: cada reserva crea un registro nuevo. Revocar llena `revoked_at` en lugar de borrar.

**B1-bis. Menor de edad y responsable legal que lo acompaña** (misma migración)
- `appointment.is_minor` (bool): **señal explícita** de que la cita es para un menor, marcada por quien reserva. Se guarda en la cita, no en el paciente, porque el paciente cumple años.
- Tabla nueva `legal_guardian`, una por cita de menor (quien acompaña puede cambiar de una visita a otra):
```
legal_guardian
  id
  appointment_id        → appointment.id (único)
  full_name
  document_type         'CC' | 'CE' | 'PA' | 'PPT'  (el responsable es mayor de edad)
  document_number
  relationship          'madre' | 'padre' | 'tutor_legal' | 'otro_representante'
  relationship_detail   texto libre si es 'otro_representante' (p. ej. abuela con custodia)
  phone                 celular de contacto: la confirmación de la cita va a este número
  email                 opcional
  accompanies           bool, siempre true en la reserva: la persona declara que acompañará al menor a la consulta
  created_at
```
- Los datos del responsable son datos personales de **otro** titular: entran en la exportación, la rectificación y la supresión de la Fase D, y su autorización queda en el mismo `ConsentRecord` (`granted_by = 'representante'`, `guardian_id`).

**B2. API `POST /api/v1/appointments`** (`Backend/app/routes/api_v1/public.py`)
- Campos nuevos obligatorios: `consent.general === true`, `consent.sensitive === true` y `consent.policy_version` igual a la vigente. Si faltan → `400` con un mensaje claro.
- Campo nuevo `is_minor` (obligatorio, booleano).
  - Si `is_minor` es `true`: el objeto `guardian` es obligatorio con todos sus campos, `guardian.accompanies` debe ser `true` y `granted_by = 'representante'`.
  - **Coherencia con la edad:** `is_minor = true` con `age ≥ 18`, o `is_minor = false` con `age < 18` → `400` con un mensaje que explica la contradicción. El backend nunca decide en silencio.
  - El documento del responsable no puede ser igual al del menor.
- La cita, el paciente, el responsable legal y el `ConsentRecord` se guardan en la **misma transacción**.

**B3. Asistente de reserva** (`frontend/components/public/BookingWizard.tsx`)
- **Señal de menor de edad, al inicio del paso «Tus datos»:** pregunta obligatoria «¿Para quién es la cita?» con dos opciones grandes tipo tarjeta, en un `role="radiogroup"` como las del resto del asistente:
  - «Para mí (soy mayor de edad)»;
  - «Para un menor de edad que acompaño».
- **Si elige «menor de edad»:**
  - El formulario se divide en dos bloques con encabezado propio:
    1. «Datos del menor»: nombre, documento (tarjeta de identidad o registro civil) y edad.
    2. **«Responsable legal que lo acompaña»**: nombre completo, tipo y número de documento, parentesco (selector; «Otro representante legal» abre el campo de detalle), celular y correo opcional.
  - Una casilla obligatoria: «Declaro que soy el padre, la madre o el representante legal del menor y que lo acompañaré a la consulta».
  - Los textos se adaptan: «Lo usamos para confirmar la cita» pasa al celular del responsable, el celular del menor queda opcional y las autorizaciones se redactan en nombre del representante.
  - Al aparecer el bloque se anuncia con `aria-live="polite"` y el foco no salta: el usuario sigue en orden natural.
- **Coherencia con la edad:** si eligió «Para mí» y escribe una edad menor de 18, o eligió «menor» y escribe 18 o más, se muestra un aviso junto al campo con un botón para cambiar la opción. No se cambia sola.
- Resto del paso «Tus datos»:
  - aviso de privacidad (A2);
  - **casilla 1 (obligatoria):** «Autorizo el tratamiento de mis datos personales (o los del menor que represento) según la Política de Tratamiento»;
  - **casilla 2 (obligatoria):** «Autorizo de forma explícita el tratamiento de datos de salud. Sé que entregarlos es facultativo; si no autorizo, puedo agendar por teléfono»;
  - **casilla 3 (opcional):** recordatorios;
  - ninguna casilla viene marcada de antemano; los textos son accesibles (`<label>`, `aria-describedby`) y los errores se anuncian con `role="alert"`, como el resto del asistente.
- Paso «Confirmar»: resumen de las autorizaciones otorgadas y, si es un menor, una sección «Responsable legal» con sus datos. El mensaje final dice que la confirmación se enviará al celular del responsable.

**B5. Señal de menor en el panel**
- «Citas»: insignia **«Menor»** junto al paciente y columna de contacto con el nombre, el parentesco y el celular del responsable.
- Ficha del paciente (Fase D): sección «Responsables legales» con el historial por cita.
- Dashboard: las citas de hoy marcan las de menores, para que el consultorio verifique en recepción que quien acompaña es la persona registrada.

**B4. Texto de la autorización versionado**
- Los textos de las casillas viven en un solo módulo (`frontend/lib/consent.ts`). El backend recibe y guarda el `text_hash` de lo que se mostró, para poder probar después qué aceptó el titular.

**Criterios de aceptación:**
- No se puede crear una cita sin las dos autorizaciones obligatorias, ni para un menor sin los datos del responsable legal y su declaración de que lo acompaña.
- La señal de menor y la edad nunca se contradicen en lo que se guarda.
- Las citas de menores se distinguen a simple vista en el panel, con el contacto del responsable.
- Cada cita tiene su `ConsentRecord`.
- Tests de API para cada caso.

---

### Fase C — Canal de derechos del titular (≈ 1,5 días)

**C1. Formulario público `/privacidad/solicitud`**
- Tipos de solicitud:
  - consulta (conocer mis datos);
  - actualización o rectificación;
  - supresión;
  - revocatoria de la autorización;
  - prueba de la autorización;
  - queja.
- Campos: nombre, documento, medio de respuesta (correo o celular), descripción y casilla de aceptación de la política.
- La respuesta **nunca** muestra datos en pantalla: el consultorio verifica la identidad y responde por el medio indicado.
- Límite de envíos por IP, igual que las reservas.

**C2. Modelo `DataRequest` y API**
```
data_request
  id, radicado (p. ej. HD-2026-0001), type, status ('recibida', 'en_tramite', 'respondida', 'rechazada')
  requester_name, requester_document, contact_channel, contact_value, description
  patient_id (se enlaza al verificar la identidad)
  received_at, due_at (calculado), extended_at, responded_at, response_summary
```
- `POST /api/v1/privacy/requests` (público): devuelve el número de radicado.
- `GET/PUT /api/v1/admin/privacy/requests` (`@admin_required`), con registro en el log de auditoría.
- **Cálculo de `due_at` en días hábiles:** 10 para consultas y 15 para reclamos (actualización, rectificación, supresión, revocatoria, queja), con prórroga posible. Hay que excluir sábados, domingos y **festivos colombianos**: tabla de festivos o la librería `holidays`, que se añade a `requirements.in`.

**C3. Panel: página «Solicitudes de datos»** (`frontend/app/(admin)/privacy-requests/page.tsx`)
- Lista con el radicado, el tipo, los días hábiles restantes (rojo si está vencida o a ≤ 2 días) y un filtro por estado.
- El contador de «solicitudes pendientes» se muestra también en el dashboard.

**Criterios de aceptación:**
- Un titular puede radicar una solicitud y recibe su número.
- El administrador la ve con su fecha límite correcta, días festivos incluidos.
- Tests del cálculo de días hábiles.

---

### Fase D — Gestión de pacientes en el panel (≈ 1,5 días)

Necesaria para responder las solicitudes de la Fase C. También resuelve el punto 2 del estado del proyecto: el teléfono del paciente no se ve en el panel.

**D1. API de pacientes** (`Backend/app/routes/api_v1/admin.py`, todo con `@admin_required` y en el log de auditoría):
- `GET /admin/patients?q=`: búsqueda por nombre o documento.
- `GET /admin/patients/<id>`: datos, citas e historial de autorizaciones.
- `PUT /admin/patients/<id>`: actualización y rectificación.
- `GET /admin/patients/<id>/export`: JSON (o PDF) con todos los datos del titular, para responder una consulta.
- `POST /admin/patients/<id>/revoke-consent`: marca `revoked_at`; desactiva los recordatorios.
- `POST /admin/patients/<id>/anonymize`: **supresión**. Reemplaza nombre, documento, teléfono y correo por valores anónimos, conserva las citas como estadística sin identificar y deja constancia en el log. Se prefiere a un borrado físico para no romper relaciones ni estadísticas ⚖️.

**D2. Panel**
- Página nueva «Pacientes» con búsqueda y ficha: datos, citas, autorizaciones, y los botones Exportar, Revocar y Suprimir, este último con confirmación.
- En «Citas»: teléfono y documento del paciente, nombre real del médico y estados en texto legible.

**Criterios de aceptación:** cada derecho del titular se puede atender desde el panel sin tocar la base de datos a mano. Tests de anonimización: no queda ningún dato identificable.

---

### Fase E — Conservación, seguridad y operación (≈ 1 día, junto con el despliegue en el VPS)

**E1. Plazo de conservación**
- Comando `flask purge-personal-data`: anonimiza los pacientes sin citas en los últimos N meses (D3, variable `PATIENT_RETENTION_MONTHS`) y borra los `revoked_token` caducados.
- En el VPS se programa con un *timer* de systemd mensual.

**E2. Logs e IP**
- Nginx y gunicorn con rotación de logs (logrotate) y un plazo corto, p. ej. 90 días.
- Documentar el plazo en la política.

**E3. Copias de seguridad**
- `pg_dump` cifrado (p. ej. con `age` o `gpg`), con retención limitada.
- El borrado por supresión se propaga cuando las copias antiguas caducan; la política lo explica.

**E4. Encargados**
- Aceptar el DPA del proveedor del VPS y del de correo.
- Registrar en la política a qué país se transmiten los datos (D5).

**E5. Procedimiento de incidentes**
- Documento corto `docs/procedimiento-incidentes.md`: qué hacer ante una fuga de datos (contener, evaluar, avisar a los titulares afectados y reportar a la SIC dentro del plazo que fije la norma ⚖️).

**E6. Accesos**
- Revisar que solo el rol admin vea datos de pacientes, lo que ya se cumple.
- Opcional después del lanzamiento: segundo factor (2FA) para el panel.

---

### Fase F — Pruebas y cierre (≈ 0,5–1 día)

- **Tests de backend:**
  - reserva sin autorización → 400;
  - menor sin responsable legal, o sin la declaración de que lo acompaña → 400;
  - señal de menor que contradice la edad (en los dos sentidos) → 400;
  - responsable con el mismo documento que el menor → 400;
  - la exportación y la supresión incluyen al responsable legal;
  - `ConsentRecord` creado en la misma transacción;
  - días hábiles con festivos;
  - exportación completa;
  - anonimización sin datos residuales;
  - purga por plazo de conservación;
  - todos los endpoints nuevos responden 403 a usuarios que no son administradores.
- **Pruebas e2e con Playwright:**
  - reserva de un adulto;
  - reserva de un menor: elegir «menor», ver aparecer el bloque del responsable, completar y ver la insignia «Menor» en el panel;
  - cambiar de «menor» a «para mí» a mitad del paso sin perder los datos ya escritos del paciente;
  - radicar una solicitud y verla en el panel.
- **Accesibilidad:** casillas y bloque del representante con lector de pantalla.
- **Documentación:** actualizar `docs/security-audit.md` con el estado y crear el registro de tratamiento (`docs/registro-tratamiento.md`): qué datos, para qué, dónde, cuánto tiempo y quién accede.

---

## 4. Estimado

| Fase | Contenido | Días de desarrollo |
|---|---|---|
| A | Política, aviso, enlaces y ajustes de términos | 1 |
| B | Autorización en la reserva, prueba de la autorización, señal de menor con formulario del responsable legal e insignia en el panel | 2 |
| C | Canal de derechos con plazos en días hábiles | 1,5 |
| D | Gestión de pacientes en el panel | 1,5 |
| E | Conservación, logs, copias, encargados e incidentes | 1 |
| F | Pruebas y documentación | 0,5–1 |
| **Total** | | **≈ 7,5–8 días** |

Más el tiempo de **redacción y revisión legal** de la política y de los textos de autorización, que no depende del código y conviene pedir ya.

**Mínimo para lanzar** (si hay que recortar): A + B + D1 (exportar, rectificar y suprimir por API y en una ficha simple) + E1, con las solicitudes atendidas por el correo de habeas data mientras C llega en una segunda entrega.
La señal de menor y el formulario del responsable legal (B1-bis, B3, B5) **forman parte del mínimo**: sin ellos no se pueden agendar los controles de crecimiento y desarrollo cumpliendo la ley. Con ellos, el mínimo queda en **≈ 5 días**.
C y la parte restante de E pueden llegar en las primeras semanas tras el lanzamiento, siempre que el correo de habeas data esté publicado y alguien lo atienda dentro de los plazos.

## 5. Orden de trabajo sugerido

1. Pedir ya a la clienta y al abogado lo que bloquea: D1–D6 y el texto de la política.
2. Fases **B → D** en paralelo con la revisión legal: el código usa textos provisionales marcados como «BORRADOR».
3. Fase **A** cuando llegue el texto aprobado.
4. Fase **C**.
5. Fase **E** junto con el despliegue en el VPS.
6. Fase **F** antes de publicar.

Cada fase sale en su propia rama y pull request, con tests.

---

## 6. Estado

### Fase B — implementada (2026-12-11)
- Backend:
  - modelos `ConsentRecord` y `LegalGuardian`, y `appointment.is_minor` (migración `f1a2b3c4d5e6`);
  - `patient.phone` pasa a ser opcional (menores);
  - módulo `app/privacy.py` con los textos de autorización, la versión de la política (`PRIVACY_POLICY_VERSION`) y las validaciones;
  - endpoint `GET /api/v1/privacy/consent`;
  - `POST /api/v1/appointments` exige las autorizaciones, la señal de menor coherente con la edad y, para menores, el responsable legal que acompaña.
  - Cita, paciente, responsable y autorización se guardan en una sola transacción.
- Frontend: pregunta «¿Para quién es la cita?», bloque «Responsable legal que lo acompaña» con su declaración, aviso de privacidad, tres casillas sin marcar, aviso de incoherencia edad/opción con botón para corregir, y resumen con responsable y autorizaciones.
- Panel:
  - insignia «Menor» y columna «Contacto» (responsable legal o paciente, con enlace `tel:`) en «Citas»;
  - tarjeta «Citas de menores hoy» en el resumen.
  - «Hoy» se calcula ahora en la zona horaria de la clínica, no en UTC, y no cuenta las canceladas.
- Tests: 33 nuevos (`tests/test_habeas_data.py`); 103 en total.
- **Pendiente de esta fase:**
  - revisión legal de los textos: la versión por defecto es `2026-12-borrador`, y al aprobarlos se cambia `PRIVACY_POLICY_VERSION`;
  - la página `/privacidad`, enlazada desde el aviso, llega en la fase A.

### Fase D — implementada (2026-12-11)
- Backend (`app/routes/api_v1/patients.py`, solo admin, cada acción en el log de auditoría con ids, sin datos personales):
  - `GET /admin/patients?q=`: búsqueda por nombre, documento, celular **o por el responsable legal** (nombre o documento);
  - `GET /admin/patients/<id>`: ficha con citas, responsables y autorizaciones;
  - `PUT /admin/patients/<id>` y `PUT /admin/guardians/<id>`: rectificación, con las mismas validaciones que la reserva (un adulto necesita celular; el documento no puede repetirse);
  - `GET /admin/patients/<id>/export`: JSON con todos los datos del titular y de sus responsables;
  - `POST /admin/patients/<id>/revoke-consent`: marca `revoked_at`, nunca borra la prueba;
  - `POST /admin/patients/<id>/anonymize`: supresión. Exige escribir el documento del paciente; reemplaza sus datos y los de sus responsables, borra IP cifrada y navegador de las autorizaciones, revoca las vigentes, cancela las citas futuras y marca `patient.anonymized_at` (migración `a7b8c9d0e1f2`). Las citas pasadas se conservan sin identificar. Si la persona vuelve a reservar, es un paciente nuevo.
- Panel: página «Pacientes» (búsqueda y ficha con corrección de datos, responsables, citas, autorizaciones y los botones Exportar, Revocar y Suprimir con confirmación).
- «Citas»: nombre real del médico, estados legibles, el filtro «Pendiente» funciona (antes enviaba `pendiente` en lugar de `pendiente_confirmacion`) y el nombre del paciente enlaza a su ficha.
- Las marcas de tiempo en UTC se envían con `Z` para que el panel las muestre en hora local.
- Tests: 28 nuevos (`tests/test_patients.py`); 131 en total.
- **Pendiente:** la recepción y el seguimiento de las solicitudes (plazos de 10 y 15 días hábiles) llegan en la fase C; la purga automática por plazo de conservación, en la fase E.

### Fase C — implementada (2026-12-11)
- Backend:
  - modelo `DataRequest` (migración `b8c9d0e1f2a3`) con radicado `HD-AAAA-NNNN`, estado, solicitante (titular o representante legal y a quién representa), medio de respuesta, fecha límite, prórroga y respuesta;
  - `app/services/business_days.py`: días hábiles colombianos con la librería `holidays` (festivos trasladados incluidos);
  - plazos: consultas (conocer datos, copia de la autorización) 10 días hábiles con prórroga de 5; reclamos (actualización, revocatoria, supresión, queja) 15 con prórroga de 8. Se cuentan desde el día siguiente a la radicación, en hora de la clínica;
  - `GET /api/v1/privacy/requests/options` y `POST /api/v1/privacy/requests` (público, 5 por hora por IP): devuelve solo el radicado y la fecha límite, nunca datos personales;
  - `GET/PUT /api/v1/admin/privacy/requests[/<id>]`: bandeja ordenada por vencimiento, sugerencia de pacientes por documento (del titular o de su responsable legal), enlace al paciente, una sola prórroga con motivo y solo antes del vencimiento, cierre con resumen obligatorio. Cerrada, no se modifica;
  - el resumen del panel cuenta las solicitudes abiertas y las vencidas; la ficha del paciente lista sus solicitudes.
- Web: formulario `/privacidad/solicitud`, enlazado desde el pie de página («Tus datos personales»).
- Panel: página «Solicitudes de datos» (lista con días hábiles restantes en rojo, ámbar o verde, y detalle con los pasos del trámite).
- Tests: 45 nuevos (`tests/test_privacy_requests.py`), incluidos los festivos; 176 en total.
- **Pendiente:**
  - avisar al consultorio cuando llega una solicitud (correo o WhatsApp), junto con las notificaciones de reservas;
  - los datos de una solicitud se conservan aunque se supriman los del paciente: son la prueba de que se atendió. Confirmar con el abogado el plazo de conservación (D3).

### Fase A — implementada como borrador (2026-12-11)
- Backend:
  - `app/privacy_policy.py` arma la política (11 secciones) a partir de la configuración; `GET /api/v1/privacy/policy` la devuelve con su versión, fecha de vigencia, datos del responsable, los datos que faltan y una huella SHA-256 del texto. La versión es la misma `PRIVACY_POLICY_VERSION` que se registra en cada autorización (cumple A3 sin endpoint aparte);
  - variables nuevas: `PRIVACY_EFFECTIVE_DATE`, `PRIVACY_CONTROLLER_NAME`, `PRIVACY_CONTROLLER_DOCUMENT`, `PRIVACY_CONTACT_ADDRESS`, `PRIVACY_CONTACT_EMAIL`, `PRIVACY_CONTACT_PHONE`, `PRIVACY_HOSTING_PROVIDER` y `PATIENT_RETENTION_MONTHS` (README).
- Frontend:
  - página `/privacidad` con índice, aviso de borrador y los datos pendientes resaltados;
  - pie de página: «Política de privacidad» y «Ejercer mis derechos»;
  - términos: la sección 3 remite a la política, la 4 ya no promete cancelación en línea y la 5 remite a los datos de contacto de la política.
- Tests: 6 nuevos (`tests/test_privacy_policy.py`); 182 en total.
- **Pendiente para publicarla como definitiva:**
  - datos del responsable (D1): cédula o NIT, correo y teléfono para datos personales;
  - proveedor y país del VPS (D5) y plazo de conservación (D3, hoy 24 meses);
  - revisión del abogado de todo el texto y de los textos de autorización (`app/privacy.py`);
  - al aprobarla: `PRIVACY_POLICY_VERSION=2027-01-v1` (por ejemplo) y `PRIVACY_EFFECTIVE_DATE`;
  - la anonimización automática que anuncia la sección de conservación llega en la fase E.

### Fase E — implementada (2026-12-11), falta instalarla en el VPS
- Backend:
  - `app/services/retention.py`: la supresión del panel y la purga automática comparten la misma función de anonimización;
  - `flask purge-personal-data [--months N] [--dry-run]`: anonimiza a los pacientes cuya última cita (o su registro, si nunca reservaron) es anterior al plazo `PATIENT_RETENTION_MONTHS`. Una cita futura los deja dentro del plazo y una solicitud de datos abierta los excluye. También borra los tokens revocados caducados. Cada paciente queda en el log de auditoría (`patient.retention_purge`, solo ids);
  - variables `LOG_RETENTION_DAYS` (90) y `BACKUP_RETENTION_DAYS` (30). La política publica ambos plazos, que las copias son diarias y cifradas, que la supresión llega a las copias cuando caducan y que hay un procedimiento ante incidentes.
- Operación (`deploy/`, plantillas para el VPS):
  - timers de systemd: purga el día 1 de cada mes y copia diaria;
  - `backup.sh`: `pg_dump` comprimido y cifrado con la clave pública de `age` (la privada no está en el servidor), con borrado de las copias más antiguas que el plazo;
  - journald guarda los logs de gunicorn 90 días; Nginx ya rota a 14;
  - `deploy/README.md`: instalación, prueba de restauración y qué hacer con los suprimidos si se restaura una copia.
- `docs/procedimiento-incidentes.md`: contener, registrar, evaluar, reportar a la SIC, avisar a los titulares y cerrar.
- E6 (accesos): los 27 endpoints `/admin/*` exigen rol; los de pacientes y solicitudes, rol admin. El 2FA queda para después del lanzamiento.
- Tests: 7 nuevos (`tests/test_retention.py` y uno de la política); 189 en total.
- **Pendiente:**
  - instalar los timers, journald y las copias al preparar el VPS, y hacer la primera prueba de restauración;
  - aceptar el DPA del proveedor del VPS (y del correo, si se usa) y escribirlo en `PRIVACY_HOSTING_PROVIDER` (E4, D5);
  - completar los contactos del procedimiento de incidentes y que el abogado confirme el plazo y el canal del reporte a la SIC;
  - opcional: llevar las copias fuera del VPS (otro encargado, a nombrar en la política).
