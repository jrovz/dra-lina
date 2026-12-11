# Auditoría de seguridad — Dra. Lina

**Fecha:** 2026-12-10 · **Marco:** OWASP Top 10:2025 · **Método:** revisión estática (sin ejecutar código del proyecto ni escáneres)
**Rama:** `feat/hardening-y-cierre` (desde `master` @ `3fe2601`)

**Alcance:** backend Flask (`Backend/app`, `Backend/utils`, `wsgi.py`, `celery_app.py`), frontend Next.js (`frontend/lib`, `frontend/app/(admin)`, `frontend/app/blog`), configuración, historial de git en busca de secretos.
**Contexto de ejecución:** `Backend/app/routes/*` = servidor (Flask/gunicorn); `Backend/app/tasks.py`, `utils/*` = servidor (Celery worker); `frontend/lib/*`, `frontend/app/(admin)/*` = navegador (`"use client"`); `frontend/app/blog/[slug]/page.tsx` = renderizado servidor/cliente de Next.js.

## Resumen

El riesgo principal es **una clave de OpenAI con formato real publicada en el historial de un repositorio público de GitHub**, seguido de **ausencia total de autorización por rol**: cualquier usuario con login (incluidos los médicos) tiene permisos completos de administrador. También hay un secreto de firma JWT con valor por defecto en el código, sesiones difíciles de revocar y un flujo de reserva público que permite sobrescribir datos de pacientes ajenos.

| Severidad | Nº | | Confianza | Nº |
|---|---|---|---|---|
| Crítica | 1 | | Alta | 7 |
| Alta | 2 | | Media | 3 |
| Media | 5 | | Baja | 0 |
| Baja | 3 | | | |

No evaluado: vulnerabilidades de dependencias (A03), cabeceras y TLS del despliegue real, configuración del servidor de producción.

---

## Hallazgos

### A01 — Broken Access Control

#### OWASP-A01-001 · Endpoints de administración sin control de rol (escalada vertical)
- **CWE:** [CWE-862 Missing Authorization](https://cwe.mitre.org/data/definitions/862.html) · **Categoría:** [A01:2025](https://owasp.org/Top10/2025/A01_2025-Broken_Access_Control/)
- **Severidad: Alta** — un médico (u otro usuario no admin) obtiene control total: datos de todos los pacientes, CRUD de médicos y cambio de contraseña de otras cuentas.
- **Confianza: Alta** — no existe ninguna comprobación de `role` en `Backend/app/routes/api_v1/` ni en `auth.py`.
- **Ubicación:** `Backend/app/routes/api_v1/admin.py` (todos los endpoints, p. ej. `:22`, `:160`, `:191`, `:282`), `api_v1/ai.py`, `api_v1/tasks_status.py:9`.
  ```python
  @api_v1_bp.route('/admin/doctors/<int:doctor_id>', methods=['PUT'])
  @jwt_required()            # solo verifica que el token sea válido, no el rol
  def admin_update_doctor(doctor_id):
      ...
      if data.get('password'):
          user.password_hash = generate_password_hash(data['password'])
  ```
- **Ruta:** los médicos se crean con usuario y contraseña (`admin.py:160`) → `POST /api/v1/auth/login` emite un JWT válido con `role: doctor` → cualquier `/api/v1/admin/*` lo acepta.
- **Impacto:** lectura de citas con nombres de pacientes, cambio de contraseñas de otros médicos (toma de cuentas), borrado de contenido, gasto en APIs de IA.
- **Corrección:** decorador `@admin_required` que use `verify_jwt_in_request()` + `get_jwt()['role'] == 'admin'` y lo aplique a todos los endpoints de admin, IA y tareas. Añadir tests que comprueben 403 con token de médico. Ver [OWASP Authorization Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html).
- **Ver también A07-002:** `/auth/refresh` emite tokens **sin** el claim `role`, por lo que el decorador también debe leer el rol desde BD o el refresh debe incluirlo.

#### OWASP-A01-002 · La reserva pública sobrescribe datos de pacientes existentes
- **CWE:** [CWE-639 Authorization Bypass Through User-Controlled Key](https://cwe.mitre.org/data/definitions/639.html)
- **Severidad: Media** — cualquier persona que conozca el número de documento de un paciente puede cambiar su nombre, email, teléfono y edad sin autenticarse.
- **Confianza: Alta**
- **Ubicación:** `Backend/app/routes/api_v1/public.py:125-139` (y la ruta antigua `routes/public.py:56-64`).
  ```python
  patient = Patient.query.filter_by(document_id=data['document_id']).first()
  ...
  else:
      patient.name = data['name']
      patient.email = data.get('email')
      patient.phone = data['phone']
  ```
- **Ruta:** `POST /api/v1/appointments` (sin auth, sin límite específico) → búsqueda por `document_id` controlado por el atacante → actualización de la fila.
- **Impacto:** suplantación del canal de contacto del paciente (confirmaciones y avisos van al atacante), corrupción de datos personales de salud.
- **Corrección:** no actualizar datos de un paciente existente desde el formulario público. Guardar los datos de contacto en la propia cita, o marcar el cambio como pendiente de verificación por el admin.

### A02 — Security Misconfiguration

#### OWASP-A02-001 · La app arranca en modo desarrollo si falta `FLASK_ENV`
- **CWE:** [CWE-1188 Initialization of a Resource with an Insecure Default](https://cwe.mitre.org/data/definitions/1188.html)
- **Severidad: Media** — en producción sin `FLASK_ENV`, `wsgi.py` carga `DevelopmentConfig` (DEBUG, SQLite local, tokens de 1 h).
- **Confianza: Media** — depende de cómo esté configurado el servidor real (no disponible).
- **Ubicación:** `Backend/app/__init__.py:19-20`, `Backend/wsgi.py:7,10`, `Backend/app/config.py:34-38`.
- **Evidencia de que ya ocurrió:** `error_log.txt` (versionado en el repo) es una página del depurador Werkzeug con traceback, rutas y el secreto de la consola de depuración `[SECRET MASKED]`.
- **Corrección:** usar `ProductionConfig` por defecto en `wsgi.py`, y que esa configuración falle al arrancar si faltan `SECRET_KEY`, `JWT_SECRET_KEY` o `DATABASE_URL`. Borrar `error_log.txt` y `__pycache__/*.pyc` del repo y añadirlos a `.gitignore`.

#### OWASP-A02-002 · CORS: aceptable, con un detalle
- **Severidad: Informativa** · **Confianza: Alta**
- `CORS_ORIGINS` tiene una lista de orígenes (no `*`) y el JWT viaja en la cabecera `Authorization`, no en una cookie, así que CORS no expone respuestas autenticadas. El valor por defecto incluye `localhost` también en producción (`config.py:27`). Recomendación: en `ProductionConfig`, exigir `CORS_ORIGINS` explícito.

### A04 — Cryptographic Failures

#### OWASP-A04-001 · Secreto de firma JWT y de tokens con valor por defecto en el código
- **CWE:** [CWE-321 Use of Hard-coded Cryptographic Key](https://cwe.mitre.org/data/definitions/321.html)
- **Severidad: Alta** — si el entorno no define las variables, cualquiera que lea este repo público puede firmar un JWT con `role: admin`.
- **Confianza: Media** — no se puede verificar el entorno real; el código no impide el fallo.
- **Ubicación:** `Backend/app/config.py:14,18`
  ```python
  SECRET_KEY = os.getenv('SECRET_KEY', '[SECRET MASKED]')
  JWT_SECRET_KEY = os.getenv('JWT_SECRET_KEY', SECRET_KEY)
  ```
  `ProductionConfig` hereda ambos valores sin validarlos. Además, `services/booking.py:89,96` lee `os.getenv('SECRET_KEY')` directamente (ignora la config de Flask): si la variable falta, la firma de tokens de confirmación falla.
- **Corrección:** quitar los valores por defecto en producción y fallar al arrancar. Usar secretos distintos y aleatorios (≥ 32 bytes) para Flask y JWT, y `current_app.config['SECRET_KEY']` en `booking.py`. [Cheat Sheet: Secrets Management](https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html).

### A05 — Injection

#### OWASP-A05-001 · XSS almacenado en artículos del blog
- **CWE:** [CWE-79 Improper Neutralization of Input During Web Page Generation](https://cwe.mitre.org/data/definitions/79.html)
- **Severidad: Media** — un script en un artículo se ejecuta en el sitio público para todos los visitantes y en el mismo origen que el panel, donde los tokens están en `localStorage`.
- **Confianza: Media** — quien escribe es un usuario autenticado (hoy cualquiera con login, por A01-001) o el LLM, que redacta a partir de resultados de búsqueda web (`utils/research_graph.py`), lo que abre la puerta a inyección de prompt indirecta.
- **Ubicación:** `frontend/app/blog/[slug]/page.tsx:76` → `dangerouslySetInnerHTML={{ __html: post.content }}`. El backend guarda `content` sin sanitizar (`api_v1/admin.py:69-80, 92-95`).
- **Corrección:** sanitizar con una lista blanca de etiquetas al guardar (backend, `nh3`/`bleach`) **y** al renderizar (`isomorphic-dompurify`). Añadir una CSP estricta en `next.config.ts`. [XSS Prevention Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.html).

### A06 — Insecure Design

#### OWASP-A06-001 · Reglas de negocio de la reserva sin validar en el servidor
- **CWE:** sin un CWE específico verificado para A06 en este caso (lógica de negocio).
- **Severidad: Media** — un script anónimo puede llenar la agenda o bloquear a todos los médicos.
- **Confianza: Alta**
- **Ubicación:** `Backend/app/routes/api_v1/public.py:100-152`, `Backend/app/services/booking.py:63-83`.
  - `check_availability(service_id, …)` **no filtra por médico**: una cita con cualquier médico bloquea esa franja para todos.
  - No se comprueba que `doctor_id` sea un médico, que la hora esté dentro de su `WorkSchedule` ni que la fecha sea futura.
  - El límite es solo el global (200/hora por IP). La reserva no tiene un límite propio ni CAPTCHA.
  - No hay bloqueo contra reservas simultáneas (condición de carrera entre `check_availability` y `commit`).
- **Corrección:** validar médico, horario y fecha futura en el servidor reutilizando `get_available_slots`. Filtrar el solape por `doctor_id`, limitar `POST /appointments` (p. ej. 5/hora por IP) y añadir una restricción única (`doctor_id`, `start_time`) en la BD.

### A07 — Authentication Failures

#### OWASP-A07-001 · Clave de API de OpenAI en el historial de un repositorio público
- **CWE:** [CWE-798 Use of Hard-coded Credentials](https://cwe.mitre.org/data/definitions/798.html)
- **Severidad: Crítica** — clave con formato real (`sk-…`, 164 caracteres) en `.env`, en el commit `e347c2e` (2026-01-28), publicado en `origin/master` de `github.com/jrovz/dra-lina`, que es **público**. El `.env` se borró en `7f062ea`, pero sigue en el historial.
- **Confianza: Alta** sobre la exposición; no se puede saber si la clave sigue activa.
- **Evidencia:** `git show e347c2e:.env` → `OPENAI_API_KEY=[SECRET MASKED]`. Las otras variables de ese archivo (`SECRET_KEY`, `MAIL_PASSWORD`, `GEMINI_API_KEY`) parecen valores de ejemplo, pero conviene confirmarlo.
- **Impacto:** uso fraudulento de la cuenta de OpenAI (coste) y acceso a lo que esa organización tenga en OpenAI.
- **Corrección (urgente, la hace el propietario):** 1) **revocar la clave** en el panel de OpenAI y crear otra; 2) revisar el uso y la facturación desde enero de 2026; 3) si `SECRET_KEY` o `MAIL_PASSWORD` de ese `.env` se usaron en algún sitio, rotarlos también; 4) opcional: limpiar el historial con `git filter-repo` (no sirve de nada sin rotar, porque la clave ya es pública). Activar *secret scanning / push protection* en GitHub.

#### OWASP-A07-002 · Las sesiones no se pueden revocar de forma fiable
- **CWE:** [CWE-613 Insufficient Session Expiration](https://cwe.mitre.org/data/definitions/613.html)
- **Severidad: Media** · **Confianza: Alta**
- **Ubicación:** `Backend/app/routes/auth.py:17,51-64`, `config.py:20`, `frontend/lib/store.ts:21-30`, `frontend/lib/api.ts:61-80`.
  - El refresh token dura **30 días** y el logout solo revoca el access token: el refresh sigue sirviendo después de cerrar sesión.
  - `BLOCKLIST` es un `set()` en memoria: se pierde al reiniciar y no se comparte entre workers de gunicorn.
  - Ambos tokens están en `localStorage`, accesibles para cualquier XSS (ver A05-001).
  - `/auth/refresh` emite el access token sin los claims `role` y `username`.
- **Corrección:** revocar también el refresh token en el logout, guardar la lista de revocados en Redis (ya existe para Celery) o BD, y reducir el refresh a 7 días. Copiar los claims en el refresh. A medio plazo: refresh token en cookie `HttpOnly; Secure; SameSite=Strict` (con protección CSRF en `/auth/refresh`).

#### OWASP-A07-003 · Sin protección específica contra fuerza bruta en el login
- **CWE:** [CWE-307 Improper Restriction of Excessive Authentication Attempts](https://cwe.mitre.org/data/definitions/307.html)
- **Severidad: Media** · **Confianza: Alta**
- **Ubicación:** `Backend/app/routes/auth.py:20` — solo se aplica el límite global `200/hour` por IP (`config.py:24`). Los intentos fallidos no se registran.
- **Corrección:** `@limiter.limit('5/minute;20/hour')` en `/auth/login`, más un límite por usuario y un log `WARNING` en cada fallo (sin la contraseña).

### A09 — Security Logging and Alerting Failures

#### OWASP-A09-001 · Faltan eventos de seguridad y se registra el documento del paciente
- **CWE:** [CWE-778 Insufficient Logging](https://cwe.mitre.org/data/definitions/778.html) / [CWE-532](https://cwe.mitre.org/data/definitions/532.html)
- **Severidad: Baja** · **Confianza: Alta**
- No se registran logins fallidos, cambios de contraseña, borrados ni cambios de estado de citas. `routes/public.py:89` registra el `document_id` del paciente (desaparece al eliminar las rutas antiguas).
- **Corrección:** log de auditoría para las acciones de admin (quién, qué, id) sin datos personales.

### A10 — Mishandling of Exceptional Conditions

#### OWASP-A10-001 · Mensajes de error internos devueltos al cliente
- **CWE:** [CWE-209 Generation of Error Message Containing Sensitive Information](https://cwe.mitre.org/data/definitions/209.html)
- **Severidad: Baja** · **Confianza: Alta** (solo para usuarios autenticados)
- `api_v1/tasks_status.py:29` devuelve `str(result.info)` (texto de la excepción). `api_v1/ai.py:31,52` devuelve el texto de error del proveedor de IA. Además, `request.get_json()` sin comprobar si es `None` provoca errores 500 en todos los POST con un cuerpo vacío.
- **Corrección:** registrar el detalle en el servidor y devolver un mensaje genérico. Usar `request.get_json(silent=True) or {}`.

#### OWASP-A10-002 · Creación de médicos no atómica
- **Severidad: Baja** · **Confianza: Alta** — `admin_create_doctor` hace dos `commit` seguidos (`admin.py:172,182`): si falla el segundo, queda un usuario sin perfil. Corrección: un solo commit (`db.session.flush()` para obtener el id).

---

## Cobertura

| Categoría | Estado | Nota |
|---|---|---|
| A01 Access Control | Evaluado | JWT en cabecera → CSRF clásico no aplica a la API v1; `csrf.exempt` de los blueprints antiguos desaparece al borrarlos |
| A02 Misconfiguration | Parcial | Sin acceso a la configuración real del servidor ni a las cabeceras |
| A03 Supply Chain | Revisado | `pip-audit` y `npm audit` sin vulnerabilidades; versiones fijadas (ver «A03: dependencias») |
| A04 Cryptographic | Evaluado | Contraseñas con `werkzeug` (pbkdf2/scrypt): correcto |
| A05 Injection | Evaluado | Solo se usa el ORM (sin SQL crudo); el único hallazgo es XSS |
| A06 Insecure Design | Evaluado | |
| A07 Authentication | Evaluado | Sin MFA: no se reporta como hallazgo (panel con un solo admin) |
| A08 Integrity | Evaluado | Asignación de campos con listas blancas explícitas; Celery solo acepta JSON: correcto |
| A09 Logging | Parcial | No hay visibilidad de la centralización de logs ni de alertas |
| A10 Exceptions | Evaluado | |

## Prioridad de corrección

1. **Ahora, fuera del código:** revocar la clave de OpenAI (A07-001).
2. **Correcciones rápidas de alto impacto:** `@admin_required` (A01-001) y quitar los secretos por defecto + producción por defecto (A04-001, A02-001).
3. Sesiones: revocar el refresh token, lista de revocados persistente y claims en el refresh (A07-002), límite en el login (A07-003).
4. Reserva: no sobrescribir pacientes y validar médico, horario y franja (A01-002, A06-001), que encaja con la fase 2.
5. Sanitizar el blog + CSP (A05-001).
6. Errores genéricos, logs de auditoría y limpieza de archivos versionados (A10, A09, A02).

## Limitaciones

Revisión estática: no se confirmó nada en tiempo de ejecución. No se conoce el entorno de producción (variables, proxy, TLS, cabeceras), ni si la clave expuesta sigue activa, ni las CVE de las dependencias. Los hallazgos de confianza Media dependen de esos datos.

---

## Estado de corrección (fase 1, 2026-12-10)

| Hallazgo | Estado |
|---|---|
| A07-001 Clave OpenAI en el historial | **Pendiente del propietario:** revocar la clave en OpenAI |
| A01-001 Sin control de rol | Corregido: `app/security.py::admin_required` (rol leído de BD) + tests |
| A04-001 Secretos por defecto | Corregido: sin valores por defecto; producción no arranca sin ellos |
| A02-001 Modo desarrollo por defecto | Corregido: producción por defecto, `REQUIRED_SETTINGS`, sin `debug=True` en `wsgi.py`; `error_log.txt` y `.pyc` retirados del repo |
| A02-002 CORS | Corregido: `CORS_ORIGINS` obligatorio en producción |
| A07-002 Sesiones | Corregido: tabla `revoked_token` (migración `d1e2f3a4b5c6`), el logout revoca también el refresh, refresh de 7 días con claims |
| A07-003 Fuerza bruta | Corregido: `5/minute;30/hour` en `/auth/login` + log de fallos |
| A05-001 XSS en el blog | Corregido: `nh3` al guardar y al serializar + CSP y cabeceras en `next.config.ts` |
| A09-001 Logs | Corregido: logger `audit` en las acciones de admin y los logins |
| A10-001 / A10-002 | Corregidos: errores genéricos, `get_json(silent=True)`, creación de médico en un solo commit |
| A01-002 / A06-001 Reserva | Corregido en la fase 2: no se modifican pacientes existentes; se validan médico, horario, fecha futura (zona `CLINIC_TIMEZONE`) y solape por médico; índice único parcial (`doctor_id`, `start_time`); límite 10/hora con IP real vía `PROXY_COUNT`. Limitación conocida: dos reservas simultáneas que se solapan con horas de inicio distintas pueden pasar ambas (requeriría bloqueo por médico o `EXCLUDE` en PostgreSQL) |

### A03: dependencias (comprobación en ejecución aprobada)
- `pip-audit -r Backend/requirements.txt`: sin vulnerabilidades conocidas.
- `npm audit`: 10 vulnerabilidades (1 crítica en `next@16.1.6`). Se actualizó a `next@16.5.1` / `eslint-config-next@16.5.1` + `npm audit fix`. Quedan 2 moderadas en `postcss-selector-parser` (vía `@tailwindcss/typography`, solo en tiempo de compilación); su corrección requiere una versión con cambios incompatibles.
- **Actualización (fase 4):** las 2 moderadas se corrigen con un `overrides` en `frontend/package.json` que fuerza `postcss-selector-parser@^6.1.6` (misma versión mayor). `npm audit`: 0 vulnerabilidades.
- Las dependencias del backend pasan a estar fijadas: `requirements.in` (directas) → `requirements.txt` (bloqueo con `pip-compile`, Python 3.12); herramientas de desarrollo en `requirements-dev.in` / `requirements-dev.txt`. `pip-audit -r requirements.txt`: sin vulnerabilidades. Tests: 70/70 con las versiones fijadas.

`/security-review` sobre los cambios de esta fase: sin vulnerabilidades de alta confianza.
