# Plan: chatbot de WhatsApp propio

Estado: **fases 0 y 1 programadas; la 1 está apagada y sin probar con Meta ni con la IA real. Fases 2 y 3 sin empezar** (2026-12-29).

## Decisiones tomadas

- **Opción elegida:** bot dentro de este backend, conectado directamente a la API oficial de WhatsApp (Cloud API de Meta), con Claude Haiku 5.5.
- **La web es la agenda principal:** todas las citas entran primero por la web y después una persona las pasa a SICME a mano. Por eso el bot puede fiarse de los cupos de `app/services/booking.py`.

## Qué hace y qué no hace el bot

| Hace | No hace |
|---|---|
| Informa de servicios, precios, médicos, horarios y dirección | Dar consejos médicos, interpretar síntomas o resultados |
| Consulta cupos libres reales | Crear, mover o cancelar citas desde el chat (fases 0 a 2) |
| Envía el enlace a `/reservar` ya rellenado | Pedir cédula, edad, síntomas ni datos de menores |
| Pasa a una persona (teléfono o WhatsApp del consultorio) | Decir a nadie si un paciente tiene cita |

La reserva termina siempre en la web: allí ya están las autorizaciones de la Ley 1581, el responsable legal de los menores y los límites de reserva.

## Fase 0: que todas las citas puedan entrar por la web

Estado: **programada en la rama `feat/citas-desde-panel`** (2026-12-29). Falta cargar las citas.

- **Botón «Nueva cita» en el panel** (`POST /api/v1/admin/appointments`, `NewAppointmentForm.tsx`). Sin los límites de la reserva en línea (10 por hora, 3 activas por documento, 90 días). Nace confirmada y pendiente de pasar a SICME.
- **Autorización por teléfono o en el consultorio:** `ConsentRecord` guarda el canal (`channel`) y el usuario del panel que la registró (`recorded_by_id`). No guarda IP ni navegador, porque serían los del consultorio.
- **Citas que ya estaban en SICME** (opción «Ya estaba en SICME»): se guardan como registradas allá y **sin autorización**, así que no reciben recordatorios. Se admiten fuera del horario de la web, pero no si se cruzan con otra cita de la web.

Pendiente:

1. **Carga inicial:** copiar todas las citas futuras de SICME. Hasta terminarla, esas horas salen libres.
2. ⚖️ **Texto para leer por teléfono:** hoy se leen los mismos textos de la web, y el de datos de salud dice «si no lo autorizo, puedo agendar la cita por teléfono». El abogado debe dar un texto propio y decir cómo probar la autorización verbal.
3. ⚖️ **Quien no autorice los datos de salud:** el panel no deja registrar su cita, y si se anota solo en SICME su hora sigue libre en la web. Hay que decidir cómo atender ese caso, que la política promete.

## Fase 1: bot informativo

Estado: **programada en la rama `feat/bot-whatsapp`** (2026-12-29), apagada con `WHATSAPP_ENABLED`. Instalación y variables: [`deploy/README.md`](../deploy/README.md), sección 7.

Pendiente para abrirla al público:

1. ⚖️ La Dra. Lina aprueba los textos y las palabras de urgencia (`Backend/app/services/whatsapp/texts.py`).
2. Las ~40 conversaciones con la IA real.
3. La prueba con el número de prueba de Meta.
4. Las [tareas del consultorio](#tareas-del-consultorio) y la carga inicial de citas de la fase 0.

### Recorrido de un mensaje

1. Meta llama a `POST /api/v1/whatsapp/webhook`.
2. El backend comprueba la firma `X-Hub-Signature-256` con el secreto de la app. Si no coincide, 403.
3. Descarta repetidos por id de mensaje (la guía de Meta dice que reintenta durante 7 días), encola y responde 200.
4. El proceso en segundo plano carga la conversación, llama a Claude y envía la respuesta.

`GET` en la misma ruta atiende la verificación inicial de Meta.

### Archivos

| Archivo | Contenido |
|---|---|
| `app/routes/api_v1/whatsapp.py` | Webhook: verificación, firma, repetidos y cola. **Exento del límite general de 200 peticiones por hora**, que bloquearía a Meta |
| `app/services/whatsapp/inbox.py` | Firma, lectura del aviso de Meta y paso a la cola |
| `app/services/whatsapp/client.py` | Único punto que llama a la API de Meta (texto y botón con enlace) |
| `app/services/whatsapp/bot.py` | Instrucciones y ciclo de respuesta |
| `app/services/whatsapp/tools.py` | Herramientas de Claude |
| `app/services/whatsapp/texts.py` | Textos fijos y palabras de urgencia, para aprobar |
| `app/services/whatsapp/conversation.py` | Historial (24 horas desde el último mensaje), repetidos y límites diarios, en Redis |
| `app/tasks.py` | Tarea `whatsapp.reply`, sin guardar resultado |
| `app/services/ai/models.py` y `client.py` | Modelo del bot aparte (`AI_BOT_MODEL`), sin ofrecerlo en el editor del blog |

### Herramientas de Claude (solo lectura)

- `listar_servicios`, `listar_medicos`: datos de la base.
- `buscar_cupos(servicio, medico, desde)`: usa `get_available_slots`; devuelve pocos cupos.
- `enlace_reserva(servicio, medico, fecha, hora)`: el **servidor** arma la dirección; Claude nunca la escribe.
- `pasar_a_persona(motivo)`: envía el contacto del consultorio.
- `avisar_urgencia()`: segunda red. Si Claude ve una urgencia que la lista no detectó, el sistema envía el mismo texto fijo.

### Protecciones

- **Urgencias:** lista de palabras de alarma revisada antes de llamar a la IA, con respuesta fija (línea 123 y acudir a urgencias). ⚖️ La lista y el texto los aprueba la Dra. Lina.
- **Primer mensaje:** avisa que es un asistente automático, enlaza a la política de datos y pide no enviar información médica.
- **Audios, fotos y documentos:** no se descargan; responde que solo lee texto.
- **Fallo de la IA:** respuesta fija con el contacto. Haiku 5.5 no tiene modelo de respaldo en la API, así que un rechazo también termina aquí.
- **Gasto:** máximo de mensajes por número al día, máximo diario total y respuestas cortas.
- **Teléfono oculto:** quien usa nombre de usuario en WhatsApp puede no mostrar su número. El bot lo identifica y le responde con el id que da Meta. La fase 3 debe contar con esto, porque planea ligar los botones a un teléfono.
- **Registros:** solo ids y estados; nunca el texto ni el teléfono completo.

### Servidor

- Servicio nuevo `dra-lina-worker` (Celery, un solo proceso para conservar el orden). Hoy Celery está en el código, pero no corre en el servidor.
- `deploy/deploy.sh` debe reiniciarlo. Lo hace solo si el servicio está instalado, y entonces exige su permiso en `/etc/sudoers.d/dra-lina-deploy`: **se añade a mano al instalar el servicio**, no antes de desplegar.
- Variables nuevas: `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_APP_SECRET`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_API_VERSION`, `WHATSAPP_HANDOFF_CONTACT`, `PUBLIC_SITE_URL`, `AI_BOT_MODEL`, `WHATSAPP_ENABLED` (apaga el bot sin desplegar).

### Pruebas

- Automáticas, sin llamadas reales: firma válida e inválida, repetidos, límite general, urgencias, fallo de IA, audio, enlace correcto y borrado a las 24 horas. Se usa `fake_claude` y un cliente de Meta simulado.
- Unas 40 conversaciones de ejemplo con la IA real (cuesta centavos; pedir permiso antes): precios, cupos, síntomas, urgencias, menores e intentos de manipular al bot.
- Con el número de prueba de Meta antes de usar el definitivo.

**Listo cuando:** ninguna conversación de prueba da consejo médico, inventa precios o cupos, ni omite una urgencia.

## Fase 2: recordatorios

- Comando `flask send-reminders` lanzado por un timer de systemd, como la purga mensual. Avisa el día anterior.
- Solo citas activas cuya autorización tenga `scope_reminders` y no esté revocada. En menores, al teléfono del responsable legal.
- Plantilla de tipo «utility» aprobada por Meta, con fecha, hora y consultorio. **Sin el servicio**, que puede revelar información de salud.
- Tabla nueva para no repetir envíos: cita, hora avisada, id de Meta y estado. Si la cita se reprograma, se vuelve a avisar.
- «BAJA» deja de enviar recordatorios a ese número.
- Los celulares se guardan como texto libre: hay que normalizarlos a `+57…` y mostrar en el panel los que no sirvan.

## Fase 3: confirmar o cancelar con botones

- Botones «Confirmo» y «No puedo ir» en el recordatorio, ligados a esa cita y a ese teléfono.
- Confirmar pasa la cita a `confirmada`. Cancelar libera el cupo y deja la cita pendiente de cancelar en SICME, algo que `app/services/sicme.py` ya calcula.

## Tareas del consultorio

1. Conseguir un número que reciba SMS o llamadas y **no esté en WhatsApp** (puede ser fijo).
2. Crear la cuenta de Meta del consultorio, la app y registrar una tarjeta. Desde el 1 de octubre de 2026, Meta no entrega respuestas a cuentas sin medio de pago.
3. Definir el contacto al que pasa el bot y su horario.
4. Aprobar los textos fijos: bienvenida, urgencias y paso a una persona.
5. ⚖️ Completar la política de datos (hoy es un borrador), añadir a Meta y Anthropic como terceros que tratan datos, y pasar la revisión legal. **Necesario antes de abrir el bot al público.**

## Costos estimados

Con 300 conversaciones de 8 respuestas y 300 recordatorios al mes:

| Concepto | USD al mes |
|---|---|
| Respuestas: 2.400, de las que 1.000 son gratis, a 0,002 | 2,80 |
| Recordatorios: 300 a 0,002 | 0,60 |
| Claude Haiku 5.5: unos 10.000 tokens de entrada y 400 de salida por respuesta | 2,90 |
| **Total** | **≈ 6,30** |

La tarifa de 0,002 rige desde el 1 de enero de 2027 según terceros; Meta confirma que sube, pero no se comprobó la cifra en su tabla oficial. No incluye el número de teléfono, impuestos ni la revisión legal.

## Por comprobar con el número de prueba

- Si Meta exige revisar la app para usar un número propio.
- Si el token de usuario del sistema caduca (la guía muestra 60 días). Si caduca, hace falta un aviso para renovarlo.
- Que Meta acepte al consultorio: su política restringe los productos médicos y los datos de salud, y no aclara el caso de agendar citas.

## Orden y ramas

Una rama y un PR por fase, desde `master` y después de integrar `feat/pasar-a-sicme`, porque las fases 0 y 3 dependen de ella. La fase 1 se puede programar en paralelo con la 0, pero **no se abre al público hasta terminar la carga inicial de citas**.
