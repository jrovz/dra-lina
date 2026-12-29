# Operación en el VPS: conservación, copias y logs

Plantillas para la fase E del plan de habeas data (`docs/plan-habeas-data.md`). Para el trabajo diario en el servidor (servicios, logs, actualizaciones, qué hacer cuando algo falla), ver [`docs/guia-servidor.md`](../docs/guia-servidor.md). Se instalan una sola vez al preparar el VPS; el despliegue con GitHub Actions solo actualiza el código.

Suponen esta organización, que se puede ajustar en los archivos:

| Qué | Dónde |
|---|---|
| Código | `/srv/dra-lina` (clon del repositorio) |
| Entorno virtual del backend | `/srv/dra-lina/Backend/.venv` |
| Usuario del sistema | `dra-lina` |
| Variables del backend | `/etc/dra-lina/backend.env` |
| Variables de las copias | `/etc/dra-lina/backup.env` |

## 1. Purga mensual por plazo de conservación

`flask purge-personal-data` anonimiza a los pacientes sin citas en `PATIENT_RETENTION_MONTHS` meses (24 por defecto) y borra los tokens revocados caducados. No toca a quien tenga una solicitud de datos abierta.

Antes de activarla, mira qué haría:

```bash
sudo -u dra-lina bash -c 'set -a; . /etc/dra-lina/backend.env; cd /srv/dra-lina/Backend && FLASK_APP=wsgi.py .venv/bin/flask purge-personal-data --dry-run'
```

Activarla (día 1 de cada mes, 03:30):

```bash
sudo cp deploy/systemd/dra-lina-purge.* /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now dra-lina-purge.timer
```

Cada ejecución queda en el log de auditoría (solo ids) y en `journalctl -u dra-lina-purge`.

## 2. Copias de seguridad cifradas

`deploy/backup.sh` hace `pg_dump`, lo comprime y lo cifra con [age](https://github.com/FiloSottile/age) usando una **clave pública**. La clave privada se guarda fuera del servidor (gestor de contraseñas del consultorio y una copia en papel o USB): si alguien entra al servidor, no puede leer las copias.

1. En tu equipo, no en el VPS: `age-keygen -o dra-lina-backup.key`. Guarda ese archivo en un lugar seguro y copia la línea `public key: age1...`.
2. En el VPS: `sudo apt install age postgresql-client`.
3. Crea `/etc/dra-lina/backup.env` (permisos `600`, dueño `dra-lina`):

   ```
   DATABASE_URL=postgresql://usuario:clave@localhost/dra_lina
   BACKUP_DIR=/var/backups/dra-lina
   BACKUP_AGE_RECIPIENT=age1...
   BACKUP_RETENTION_DAYS=30
   ```

4. Activa el timer (todos los días, 02:15):

   ```bash
   sudo install -d -o dra-lina -g dra-lina -m 700 /var/backups/dra-lina
   sudo cp deploy/systemd/dra-lina-backup.* /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl enable --now dra-lina-backup.timer
   sudo systemctl start dra-lina-backup.service && journalctl -u dra-lina-backup -n 5
   ```

5. **Prueba de restauración** (al instalar y luego cada 3 meses), en tu equipo y contra una base de prueba, nunca la de producción:

   ```bash
   age -d -i dra-lina-backup.key dra-lina-AAAAMMDD-HHMMSS.sql.gz.age | gunzip | psql postgresql://localhost/dra_lina_restore
   ```

Las copias se guardan en el mismo VPS. Para sobrevivir a la pérdida del servidor conviene llevarlas también a otro sitio (por ejemplo con `rclone` a un almacenamiento de objetos); ese proveedor sería otro encargado del tratamiento y habría que nombrarlo en la política.

**Supresión y copias:** cuando se suprimen los datos de un paciente, siguen en las copias anteriores hasta que caducan (`BACKUP_RETENTION_DAYS`). La política lo explica. Si alguna vez se restaura una copia, hay que volver a suprimir a los pacientes suprimidos después de la fecha de esa copia: búscalos en el log de auditoría (`action=patient.anonymize` y `action=patient.retention_purge`).

## 3. Logs

- **gunicorn** escribe en journald a través de systemd. Para borrar sus logs a los 90 días:

  ```bash
  sudo install -D -m 644 deploy/journald/90-dra-lina-retention.conf /etc/systemd/journald.conf.d/90-dra-lina-retention.conf
  sudo systemctl restart systemd-journald
  ```

- **Nginx** en Debian/Ubuntu ya rota sus logs a diario y guarda 14 (`/etc/logrotate.d/nginx`), que es menos que 90 días; no hace falta cambiarlo. Si se sube ese número, no debe pasar de 90.

Si cambias estos plazos, cambia también `LOG_RETENTION_DAYS` y `BACKUP_RETENTION_DAYS` en `backend.env`: la página `/privacidad` publica esos números.

## 4. Encargados del tratamiento

Antes de lanzar, acepta y guarda (en PDF, con la fecha) el acuerdo de tratamiento de datos (DPA) del proveedor del VPS y, si se usa, del proveedor de correo. Escribe el proveedor y el país del servidor en `PRIVACY_HOSTING_PROVIDER`.

## 5. Incidentes

Ver [`docs/procedimiento-incidentes.md`](../docs/procedimiento-incidentes.md).

## 6. Estudio de IA del blog (Claude)

El texto y la búsqueda de fuentes del editor usan Claude (`Backend/app/services/ai/`). La imagen sigue con OpenAI.

En `/etc/dra-lina/backend.env`:

| Variable | Para qué | Por defecto |
|---|---|---|
| `ANTHROPIC_API_KEY` | Clave de la API de Claude (Claude Console) | obligatoria en el VPS |
| `AI_TEXT_MODEL` | Modelo de texto por defecto | `claude-opus-5-5` |
| `AI_TEXT_MODELS` | Modelos que acepta el backend (separados por comas) | `claude-opus-5-5,claude-sonnet-5-5` |
| `AI_TRUSTED_DOMAINS` | Dominios donde busca fuentes | OMS, OPS, MinSalud, INS, NIH, CDC, MedlinePlus |

Cada llamada a Claude puede tardar hasta 150 s y el editor espera 180 s. gunicorn corta a los 30 s por defecto, así que debe arrancar con un tiempo mayor:

```bash
gunicorn --timeout 180 wsgi:app
```

En el equipo de desarrollo, en lugar de la clave sirve `ant auth login` (inicio de sesión en el navegador con una cuenta de Claude Console).

## 7. Bot de WhatsApp

Responde preguntas sobre servicios, precios, horarios y cupos, y envía el enlace de reserva ([`docs/plan-chatbot-whatsapp.md`](../docs/plan-chatbot-whatsapp.md)). Meta entrega los mensajes en `https://TU_DOMINIO/api/v1/whatsapp/webhook`; la API los pone en una cola de Redis y `dra-lina-worker` los responde.

**Está apagado hasta poner `WHATSAPP_ENABLED=1`.** Antes de abrirlo al público faltan las tareas del consultorio que lista el plan.

En `/etc/dra-lina/backend.env`:

| Variable | Para qué | Por defecto |
|---|---|---|
| `WHATSAPP_ENABLED` | `1` enciende el bot; vacío lo apaga | apagado |
| `WHATSAPP_TOKEN` | Token de Meta para enviar mensajes | obligatoria |
| `WHATSAPP_PHONE_NUMBER_ID` | Id del número en Meta (no es el teléfono) | obligatoria |
| `WHATSAPP_APP_SECRET` | Secreto de la app de Meta; comprueba que los avisos vienen de Meta | obligatoria |
| `WHATSAPP_VERIFY_TOKEN` | Clave inventada por ti; se escribe igual en Meta al registrar el webhook | obligatoria para registrar el webhook |
| `WHATSAPP_HANDOFF_CONTACT` | Contacto al que pasa el bot, tal como lo leerá el paciente: `"300 000 0000, lunes a viernes de 8 a 5"` | obligatoria |
| `PUBLIC_SITE_URL` | Dirección de la web, `https://TU_DOMINIO` | obligatoria |
| `ANTHROPIC_API_KEY` | La misma del estudio de IA | obligatoria |
| `AI_BOT_MODEL` | Modelo de Claude del bot | `claude-haiku-5-5` |
| `WHATSAPP_DAILY_PER_USER` | Mensajes respondidos al día por persona | `30` |
| `WHATSAPP_DAILY_TOTAL` | Mensajes respondidos al día en total | `500` |
| `WHATSAPP_API_VERSION` | Versión de la API de Meta | `v27.0` |

Instalación, una sola vez y como `admin`, **después** de desplegar esta versión:

1. Permite que el despliegue reinicie el servicio nuevo (se añade una línea; la que ya existe no cambia):

   ```bash
   echo 'dra-lina ALL=(root) NOPASSWD: /usr/bin/systemctl restart dra-lina-worker' | sudo tee -a /etc/sudoers.d/dra-lina-deploy
   ```

   ```bash
   sudo visudo -c
   ```

2. Añade las variables a `backend.env` y reinicia la API: `sudo systemctl restart dra-lina-api`.

3. Instala el servicio:

   ```bash
   sudo cp /srv/dra-lina/deploy/systemd/dra-lina-worker.service /etc/systemd/system/
   ```

   ```bash
   sudo systemctl daemon-reload && sudo systemctl enable --now dra-lina-worker
   ```

4. En la app de Meta, registra la dirección del webhook con la misma clave de `WHATSAPP_VERIFY_TOKEN` y suscribe el campo `messages`.

**Apagarlo:** quita `WHATSAPP_ENABLED` y reinicia los dos: `sudo systemctl restart dra-lina-api dra-lina-worker`. Mientras está apagado, los mensajes se descartan sin respuesta.

**Textos fijos y palabras de urgencia:** `Backend/app/services/whatsapp/texts.py`.

**Qué queda guardado.** Redis conserva cada conversación hasta 24 horas después del último mensaje, y la huella (no el número) de quién escribió hasta 8 días. Los mensajes en espera incluyen el teléfono y el texto hasta que el worker los atiende. Si Redis guarda copias en disco (`/var/lib/redis`), también pasan por ahí. Los registros del servidor solo tienen estados.
