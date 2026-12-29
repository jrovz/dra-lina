# Guía del servidor (VPS Hostinger)

Manual de consulta para trabajar en el servidor donde corre la web de la Dra. Lina: qué hay instalado, dónde está cada cosa y cómo hacer las tareas de todos los días con Linux.

> No escribas aquí claves ni contraseñas: este repositorio es público. Los secretos viven solo en el servidor, en `/etc/dra-lina/`.

Contenido:

1. [Cómo está montado](#1-cómo-está-montado)
2. [Entrar al servidor](#2-entrar-al-servidor)
3. [Linux básico para este servidor](#3-linux-básico-para-este-servidor)
4. [Servicios: ver, arrancar, reiniciar](#4-servicios-ver-arrancar-reiniciar)
5. [Logs: ver qué está pasando](#5-logs-ver-qué-está-pasando)
6. [Tareas frecuentes](#6-tareas-frecuentes)
7. [Cuando algo falla](#7-cuando-algo-falla)
8. [Seguridad del día a día](#8-seguridad-del-día-a-día)
9. [Chuleta](#9-chuleta)
10. [Anexo: archivos de configuración instalados](#10-anexo-archivos-de-configuración-instalados)

---

## 1. Cómo está montado

```
 Navegador
    │  https://TU_DOMINIO
    ▼
 Nginx (puertos 80 y 443, certificado de Let's Encrypt)
    │
    ├── /api/...  ──►  gunicorn + Flask   (127.0.0.1:5000)  servicio dra-lina-api
    │                     │
    │                     ├── PostgreSQL  (base de datos: citas, pacientes, blog, usuarios)
    │                     ├── Redis       (contadores del límite de peticiones)
    │                     └── APIs externas: Claude (texto del blog), OpenAI (imágenes)
    │
    └── todo lo demás ──►  Next.js        (127.0.0.1:3000)  servicio dra-lina-web
                              └── para pintar páginas, pide datos a Flask en 127.0.0.1:5000
```

Solo Nginx está abierto a internet. Flask, Next.js, PostgreSQL y Redis escuchan únicamente en `127.0.0.1` (dentro del propio servidor).

Las llamadas de IA van directo de Nginx a Flask porque tardan hasta 3 minutos, y el proxy interno de Next.js corta a los 30 segundos.

### Dónde está cada cosa

| Qué | Dónde |
|---|---|
| Código (clon de GitHub) | `/srv/dra-lina` |
| Backend (Flask) | `/srv/dra-lina/Backend` |
| Entorno virtual de Python | `/srv/dra-lina/Backend/.venv` |
| Frontend (Next.js) y su compilación | `/srv/dra-lina/frontend` (`.next-a/` o `.next-b/`, la activa está en `.deploy-state/next-dist.env`) |
| Estado del despliegue automático | `/srv/dra-lina/.deploy-state/` |
| Permiso para reiniciar los servicios al desplegar | `/etc/sudoers.d/dra-lina-deploy` |
| Imágenes generadas por la IA | `/srv/dra-lina/Backend/static/generated_images` |
| Variables y secretos del backend | `/etc/dra-lina/backend.env` |
| Variables de las copias de seguridad | `/etc/dra-lina/backup.env` |
| Copias de seguridad cifradas | `/var/backups/dra-lina` |
| Servicios de systemd | `/etc/systemd/system/dra-lina-*.service` y `*.timer` |
| Configuración de Nginx | `/etc/nginx/sites-available/dra-lina` |
| Certificados HTTPS | `/etc/letsencrypt/` (los maneja certbot) |
| Logs de Nginx | `/var/log/nginx/access.log` y `error.log` |
| Logs de la app y de las tareas | journald (se leen con `journalctl`, ver sección 5) |

### Usuarios de Linux

| Usuario | Para qué |
|---|---|
| `admin` | Tu usuario. Entras con él y usas `sudo` para tareas de administración. |
| `dra-lina` | Usuario del sistema dueño del código. Los servicios corren con él. Úsalo para `git`, `pip`, `npm` y los comandos `flask`. GitHub Actions entra como este usuario, con una llave que solo puede ejecutar `deploy/deploy.sh`. |
| `postgres` | Administrador de PostgreSQL. Solo para crear o cambiar usuarios y bases. |
| `root` | No entres como root; usa `sudo`. |

### Qué corre solo

| Nombre | Tipo | Qué hace | Cuándo |
|---|---|---|---|
| `dra-lina-api` | servicio | API Flask con gunicorn | siempre |
| `dra-lina-web` | servicio | Web Next.js | siempre |
| `dra-lina-worker` | servicio | Bot de WhatsApp: responde los mensajes en cola | siempre, si se instaló |
| `nginx`, `postgresql`, `redis-server` | servicios | proxy, base de datos, Redis | siempre |
| `dra-lina-backup.timer` | timer | copia cifrada de la base | todos los días, 02:15 |
| `dra-lina-purge.timer` | timer | anonimiza pacientes sin citas en 24 meses (Ley 1581) | día 1 de cada mes, 03:30 |
| `certbot.timer` | timer | renueva el certificado HTTPS | dos veces al día (solo renueva si falta poco) |

Los timers de copia y purga y `dra-lina-worker` existen solo si se instalaron siguiendo [`deploy/README.md`](../deploy/README.md).

---

## 2. Entrar al servidor

Desde tu equipo:

```bash
ssh admin@IP_VPS
```

Si en tu equipo agregas esto a `~/.ssh/config`, bastará con `ssh dralina`:

```
Host dralina
    HostName IP_VPS
    User admin
```

Para trabajar como el usuario de la app (código, `flask`, `npm`):

```bash
sudo -iu dra-lina
```

Y, ya como `dra-lina`, para que los comandos `flask` encuentren la base y las claves:

```bash
cd /srv/dra-lina/Backend && set -a && . /etc/dra-lina/backend.env && set +a
```

`set -a` exporta cada variable que lee el `.`, así la ven los programas que lances después. Las variables duran mientras esté abierta esa sesión. Para volver a tu usuario: `exit`.

**Si pierdes el acceso por SSH** (llave perdida, firewall mal configurado): hPanel → VPS → *Terminal del navegador*. Desde ahí también puedes reiniciar el VPS o cambiar la contraseña de root.

---

## 3. Linux básico para este servidor

### Moverse y mirar

| Comando | Qué hace |
|---|---|
| `pwd` | Muestra en qué carpeta estás. |
| `ls -la` | Lista los archivos, incluidos los ocultos, con dueño y permisos. |
| `cd /srv/dra-lina` | Entra a una carpeta. `cd ..` sube una; `cd` sola va a tu carpeta personal. |
| `cat archivo` | Muestra un archivo completo. |
| `less archivo` | Lo muestra por páginas: flechas para moverte, `/texto` para buscar, `q` para salir. |
| `tail -n 50 archivo` | Últimas 50 líneas. Con `-f` se queda mostrando lo nuevo (salir con `Ctrl+C`). |
| `grep -i "texto" archivo` | Busca líneas que contengan un texto. |

### Editar con nano

```bash
sudo nano /etc/dra-lina/backend.env
```

| Tecla | Acción |
|---|---|
| `Ctrl+O` y luego `Enter` | Guardar |
| `Ctrl+X` | Salir (pregunta si guardar) |
| `Ctrl+W` | Buscar |
| `Ctrl+K` / `Ctrl+U` | Cortar línea / pegarla |

### sudo y permisos

- `sudo comando` ejecuta como administrador. Pide tu contraseña de `admin`.
- `ls -l` muestra permisos como `-rw-r-----  root dra-lina`: el dueño (`root`) lee y escribe, el grupo (`dra-lina`) solo lee, los demás nada. Es el estado correcto de `backend.env`.
- Si un servicio no puede leer o escribir un archivo, casi siempre es un problema de dueño: `sudo chown dra-lina:dra-lina ruta`.

### Estado de la máquina

| Comando | Qué mirar |
|---|---|
| `df -h` | Espacio en disco. Preocúpate si `/` pasa del 85 %. |
| `du -sh /var/backups/dra-lina /srv/dra-lina/Backend/static` | Cuánto ocupan las copias y las imágenes. |
| `free -h` | Memoria. La columna `available` es la que importa. |
| `htop` | Procesos en vivo, CPU y memoria (`q` para salir; instálalo con `sudo apt install htop`). |
| `uptime` | Hace cuánto arrancó el servidor y su carga. |
| `sudo ss -tlnp` | Qué programas escuchan en qué puertos. Deberías ver 80, 443, 22 y, en `127.0.0.1`, 3000, 5000, 5432 y 6379. |

---

## 4. Servicios: ver, arrancar, reiniciar

Todo lo que corre de forma permanente lo maneja **systemd** con `systemctl`.

```bash
systemctl status dra-lina-api      # ¿está corriendo? últimas líneas del log
```

En la salida, `Active: active (running)` es lo normal. `failed` o `activating (auto-restart)` en bucle indican un error: mira los logs (sección 5).

| Comando | Qué hace |
|---|---|
| `sudo systemctl restart dra-lina-api` | Reinicia la API (tras cambiar código Python o `backend.env`). |
| `sudo systemctl restart dra-lina-web` | Reinicia la web (tras recompilar el frontend). |
| `sudo systemctl reload nginx` | Recarga Nginx sin cortar conexiones (tras editar su configuración; antes, `sudo nginx -t`). |
| `sudo systemctl stop servicio` / `start servicio` | Detiene / arranca. |
| `sudo systemctl enable --now servicio` | Lo activa para que arranque solo al reiniciar el servidor, y lo arranca ya. |
| `sudo systemctl daemon-reload` | Obligatorio después de editar un archivo `.service` o `.timer`. |
| `systemctl list-units 'dra-lina*'` | Todos los servicios del proyecto y su estado. |
| `systemctl list-timers` | Timers: cuándo corrieron por última vez y cuándo vuelven a correr. |

Para ver el estado de todo de una vez:

```bash
systemctl is-active nginx postgresql redis-server dra-lina-api dra-lina-web
```

Cinco líneas `active` = todo bien.

---

## 5. Logs: ver qué está pasando

### Logs de la app (journald)

| Comando | Qué muestra |
|---|---|
| `journalctl -u dra-lina-api -n 100` | Últimas 100 líneas de la API. |
| `journalctl -u dra-lina-api -f` | La API en vivo (`Ctrl+C` para salir). Útil mientras pruebas algo en la web. |
| `journalctl -u dra-lina-api --since "1 hour ago"` | Lo de la última hora. También vale `--since today` o `--since "2026-12-16 08:00"`. |
| `journalctl -u dra-lina-api -p err` | Solo errores. |
| `journalctl -u dra-lina-web -n 100` | Web Next.js. |
| `journalctl -u dra-lina-worker -n 100` | Bot de WhatsApp: qué pasó con cada mensaje, sin el texto ni el teléfono. |
| `journalctl -u dra-lina-backup -n 20` | Resultado de las últimas copias de seguridad. |
| `journalctl -u dra-lina-purge -n 20` | Resultado de la última purga mensual. |

Un traceback de Python se lee **de abajo hacia arriba**: la última línea dice el error (por ejemplo `ModuleNotFoundError: No module named 'psycopg'`) y las anteriores, por dónde pasó.

### Log de auditoría

Las acciones administrativas (ver o suprimir un paciente, responder una solicitud de datos, la purga) se registran sin datos personales, solo con ids, en el log de la API:

```bash
journalctl -u dra-lina-api --since "30 days ago" | grep "action="
```

Por ejemplo, para encontrar las supresiones de pacientes (necesario si alguna vez se restaura una copia, ver `deploy/README.md`):

```bash
journalctl -u dra-lina-api | grep -E "action=patient\.(anonymize|retention_purge)"
```

Los logs se borran a los 90 días (`deploy/journald/90-dra-lina-retention.conf`), como anuncia la política de privacidad.

### Logs de Nginx

```bash
sudo tail -n 50 /var/log/nginx/error.log
```

```bash
sudo tail -f /var/log/nginx/access.log
```

El `access.log` tiene una línea por petición, con IP, ruta y código de respuesta (200 bien, 4xx error del visitante, 5xx error del servidor).

---

## 6. Tareas frecuentes

### 6.1 Publicar una nueva versión de la app

**Es automático.** Cada vez que se actualiza `master` en GitHub (al fusionar un PR), GitHub Actions ([`.github/workflows/deploy.yml`](../.github/workflows/deploy.yml)):

1. corre las pruebas del backend y compila el frontend;
2. si todo pasa, entra al servidor por SSH y ejecuta [`deploy/deploy.sh`](../deploy/deploy.sh) con ese commit.

El progreso se ve en GitHub → pestaña **Actions** → *Desplegar*. Si las pruebas fallan, no se despliega nada y el servidor sigue con la versión anterior. Para desplegar sin un commit nuevo: Actions → *Desplegar* → **Run workflow**.

Qué hace `deploy/deploy.sh` en el servidor:

- Avanza el código al commit probado. Solo hacia adelante (`git merge --ff-only`): si alguien editó archivos a mano en el servidor, se detiene en vez de pisarlos.
- Reinstala dependencias de Python o de npm solo si cambiaron `requirements.txt` o `package-lock.json`.
- Aplica las migraciones de la base (`flask db upgrade`).
- Compila el frontend en una carpeta nueva (alterna entre `frontend/.next-a` y `frontend/.next-b`). Mientras compila, la web sigue sirviendo la versión anterior; si la compilación falla, no se toca nada.
- Reinicia `dra-lina-api` y `dra-lina-web` (corte de pocos segundos) y comprueba que ambos respondan. Si `dra-lina-worker` está instalado, también lo reinicia; necesita su propio permiso en sudoers ([`deploy/README.md`](../deploy/README.md), sección 7).
- Guarda en `/srv/dra-lina/.deploy-state/` el último commit desplegado con éxito y la carpeta activa del frontend.

**Desplegar a mano** desde el servidor (por ejemplo, si GitHub Actions no está disponible):

```bash
sudo -iu dra-lina /srv/dra-lina/deploy/deploy.sh
```

Sin argumentos despliega el último commit de `master`.

**Si un despliegue falla**, lee el log del job en GitHub Actions: la última línea `ERROR:` dice en qué paso fue y qué revisar. Si falló después de reiniciar, mira `journalctl -u dra-lina-api -n 50` y `journalctl -u dra-lina-web -n 50`.

**Volver a la versión anterior.** La forma correcta es revertir el cambio en GitHub (`git revert <commit>` y subirlo a `master`, o el botón *Revert* del PR): eso dispara un despliegue nuevo con el código anterior. El servidor solo avanza, nunca retrocede por su cuenta.

- En una emergencia, solo para el frontend: la compilación anterior sigue en la otra carpeta. Edita `/srv/dra-lina/.deploy-state/next-dist.env` (cambia `.next-a` por `.next-b` o al revés) y `sudo systemctl restart dra-lina-web`.
- Si la versión nueva traía migraciones de base de datos, deshacerlas (`flask db downgrade`) puede perder datos; consulta antes.

### 6.2 Cambiar una variable o una clave

```bash
sudo nano /etc/dra-lina/backend.env
```

```bash
sudo systemctl restart dra-lina-api
```

El servicio solo lee el archivo al arrancar, por eso hay que reiniciar. Si cambiaste algo del bot de WhatsApp, reinicia también `dra-lina-worker`. Reglas del archivo (lo leen tanto systemd como bash, y deben entenderlo igual):

- `NOMBRE=valor`, sin espacios alrededor del `=`.
- **Si el valor tiene espacios, paréntesis u otros símbolos, va entre comillas dobles**: `PRIVACY_CONTACT_PHONE="+57 300 000 0000"`. Sin comillas, bash toma lo que va después del espacio como un comando.
- Dentro de las comillas, nada de `$`, `` ` `` ni `"`.
- Los comentarios, en su propia línea con `#`.

Para comprobar el archivo sin mostrar las claves en pantalla (no debe imprimir nada):

```bash
sudo bash -c 'set -a; . /etc/dra-lina/backend.env' 2>&1 >/dev/null
```

Si cambias `LOG_RETENTION_DAYS` o `BACKUP_RETENTION_DAYS`, cambia también la configuración real (journald y `backup.env`): la página `/privacidad` publica esos números.

### 6.3 Usuarios administradores del panel

Son cuentas de la web, guardadas en la base de datos; no son usuarios de Linux. Como `dra-lina`, con las variables cargadas (sección 2):

```bash
.venv/bin/flask create-admin --username lina --email correo@ejemplo.com
```

```bash
.venv/bin/flask create-admin --username lina --reset-password
```

El primero crea un administrador; el segundo cambia la contraseña de uno existente. La contraseña se pide oculta, mínimo 12 caracteres. No uses la variable `ADMIN_PASSWORD` en el servidor: quedaría en el historial de la terminal.

### 6.4 Base de datos

Entrar a PostgreSQL con el usuario de la app (pide la contraseña de la base):

```bash
psql -h localhost -U dra_lina -d dra_lina
```

Dentro de `psql`:

| Comando | Qué hace |
|---|---|
| `\dt` | Lista las tablas. |
| `\d appointment` | Columnas de una tabla. |
| `\x` | Alterna a vista vertical (útil con filas anchas). |
| `\q` | Salir. |

Tablas: `user`, `patient`, `legal_guardian`, `appointment`, `service`, `doctor_profile`, `work_schedule`, `blog_post`, `consent_record`, `data_request`, `revoked_token`. La tabla `user` va entre comillas dobles porque es una palabra reservada: `SELECT id, username, role FROM "user";`.

Consultas de consulta rápida:

```sql
SELECT status, count(*) FROM appointment GROUP BY status;
SELECT id, username, email, role FROM "user";
SELECT count(*) FROM patient;
```

Reglas:

- **No modifiques datos a mano** (`UPDATE`, `DELETE`) salvo emergencia y con una copia reciente. La app guarda registros de consentimiento y auditoría que el SQL directo se salta.
- No copies datos de pacientes fuera del servidor (ni a tu equipo, ni a chats): son datos de salud protegidos por la Ley 1581.
- Las tablas se crean y cambian solo con migraciones: `.venv/bin/flask db upgrade` (aplicar), `.venv/bin/flask db current` (versión actual de la base).

Cambiar la contraseña del usuario de la base:

```bash
sudo -u postgres psql -c "\password dra_lina"
```

Luego actualízala en `DATABASE_URL` de `backend.env` y de `backup.env`, y reinicia `dra-lina-api`.

> `DATABASE_URL` en `backend.env` empieza por `postgresql+psycopg2://`: SQLAlchemy 2.1 usa psycopg 3 si no se indica el driver, y el proyecto instala psycopg2. El script de copias convierte esa URL para `pg_dump`, así que en `backup.env` sirve cualquiera de las dos formas.

### 6.5 Copias de seguridad

```bash
ls -lh /var/backups/dra-lina
```

Muestra las copias con su fecha y tamaño. Debe haber una por día, durante los últimos 30.

Hacer una copia ahora (por ejemplo, antes de una actualización delicada):

```bash
sudo systemctl start dra-lina-backup && journalctl -u dra-lina-backup -n 5
```

Las copias están cifradas con `age`. La clave privada **no** está en el servidor; está en el gestor de contraseñas del consultorio. Restaurar y la prueba trimestral de restauración: [`deploy/README.md`](../deploy/README.md), sección 2.

Las copias solo incluyen la base de datos, no las imágenes del blog (`/srv/dra-lina/Backend/static/generated_images`) ni `/etc/dra-lina/`. Guarda aparte una copia de `backend.env` en el gestor de contraseñas.

### 6.6 Purga de datos personales (Ley 1581)

Ver qué haría la purga, sin cambiar nada:

```bash
.venv/bin/flask purge-personal-data --dry-run
```

(Como `dra-lina`, con las variables cargadas.) La purga real corre sola el día 1 de cada mes; revisa su resultado con `journalctl -u dra-lina-purge -n 20`.

### 6.7 Certificado HTTPS

```bash
sudo certbot certificates
```

Muestra el dominio y la fecha de vencimiento. Se renueva solo; para comprobar que la renovación funciona:

```bash
sudo certbot renew --dry-run
```

### 6.8 Actualizar el sistema operativo

Una vez al mes, o cuando Hostinger avise de un parche de seguridad:

```bash
sudo apt update && sudo apt upgrade -y
```

Si aparece el archivo `/var/run/reboot-required`, reinicia en una hora de poco uso:

```bash
sudo reboot
```

Todos los servicios arrancan solos. Al volver a entrar, comprueba con `systemctl is-active nginx postgresql redis-server dra-lina-api dra-lina-web`.

Para que los parches de seguridad se instalen solos: `sudo apt install unattended-upgrades && sudo dpkg-reconfigure -plow unattended-upgrades`.

### 6.9 Redis

```bash
redis-cli ping
```

Debe responder `PONG`. Si Redis no está corriendo, la API falla en las peticiones con límite (por ejemplo, el login).

### 6.10 Configurar el despliegue automático (una sola vez)

Así se conecta GitHub Actions con el servidor. La llave de despliegue solo puede ejecutar `deploy/deploy.sh`: aunque alguien la robara de GitHub, no podría abrir una terminal en el servidor.

**1. Trae el script al servidor por primera vez.** Cuando `deploy/deploy.sh` ya esté en `master`, como `dra-lina`:

```bash
cd /srv/dra-lina && git checkout master && git pull --ff-only
```

**2. Permite a `dra-lina` reiniciar sus dos servicios sin contraseña** (y nada más). Como `admin`:

```bash
echo 'dra-lina ALL=(root) NOPASSWD: /usr/bin/systemctl restart dra-lina-api dra-lina-web' | sudo tee /etc/sudoers.d/dra-lina-deploy
```

```bash
sudo chmod 440 /etc/sudoers.d/dra-lina-deploy && sudo visudo -c
```

`visudo -c` debe decir que los archivos están bien. Un archivo de sudoers con errores puede dejarte sin `sudo`.

**3. Haz que la web use la carpeta de compilación activa.** Agrega esta línea en la sección `[Service]` de `/etc/systemd/system/dra-lina-web.service` (ver el anexo):

```ini
EnvironmentFile=-/srv/dra-lina/.deploy-state/next-dist.env
```

```bash
sudo systemctl daemon-reload
```

**4. Primer despliegue a mano**, para comprobar que todo funciona:

```bash
sudo -iu dra-lina /srv/dra-lina/deploy/deploy.sh
```

Si termina en `==> Desplegado ...`, borra la compilación vieja, que ya no se usa: `sudo rm -rf /srv/dra-lina/frontend/.next`.

**5. Crea la llave de despliegue en tu equipo** (no en el servidor):

```bash
ssh-keygen -t ed25519 -N "" -C github-actions-deploy -f dra-lina-deploy
```

Genera `dra-lina-deploy` (privada) y `dra-lina-deploy.pub` (pública).

**6. Autoriza la llave pública en el servidor, limitada al script.** En el servidor, como `admin`:

```bash
sudo install -d -o dra-lina -g dra-lina -m 700 /home/dra-lina/.ssh
```

```bash
sudo nano /home/dra-lina/.ssh/authorized_keys
```

Pega una línea con este formato, poniendo después de `restrict ` el contenido de `dra-lina-deploy.pub`:

```
command="/srv/dra-lina/deploy/deploy.sh",restrict ssh-ed25519 AAAA... github-actions-deploy
```

```bash
sudo chown dra-lina:dra-lina /home/dra-lina/.ssh/authorized_keys && sudo chmod 600 /home/dra-lina/.ssh/authorized_keys
```

Pruébala desde tu equipo; debe ejecutar el despliegue (o decir «Ya está desplegado») y cerrarse:

```bash
ssh -i dra-lina-deploy dra-lina@IP_VPS
```

**7. Obtén la huella del servidor**, para que GitHub compruebe que se conecta al servidor correcto. En tu equipo:

```bash
ssh-keyscan -t ed25519 IP_VPS
```

Compara la huella con la del servidor antes de usarla: `ssh-keyscan -t ed25519 IP_VPS | ssh-keygen -lf -` en tu equipo debe dar lo mismo que `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` en el servidor.

**8. Guarda los secretos en GitHub.** En el repositorio: Settings → Environments → **New environment** → `production`. Dentro, en *Environment secrets*:

| Secreto | Valor |
|---|---|
| `VPS_HOST` | La IP del VPS (o el dominio). |
| `VPS_SSH_KEY` | El contenido completo del archivo `dra-lina-deploy` (privada), incluidas las líneas `-----BEGIN` y `-----END`. |
| `VPS_KNOWN_HOSTS` | La línea que dio `ssh-keyscan` en el paso 7. |

Si SSH no usa el puerto 22, crea también la variable (*Environment variables*) `VPS_PORT`.

Opcional: en ese mismo environment, *Required reviewers* hace que cada despliegue espere tu aprobación en GitHub antes de ejecutarse.

**9. Borra la llave privada de tu equipo** (`rm dra-lina-deploy`): ya está en GitHub, y si se pierde se crea otra. La pública puede quedarse.

**10. Prueba:** GitHub → Actions → *Desplegar* → **Run workflow** en `master`.

Notas:

- Las máquinas de GitHub Actions cambian de IP. Si en el firewall de Hostinger limitas el puerto 22 a ciertas IP, el despliegue no podrá entrar.
- El servidor descarga el código de GitHub por HTTPS, lo que funciona porque el repositorio es público. Si lo pasas a privado, el servidor necesitará su propia *deploy key* de lectura (GitHub → Settings → Deploy keys) y cambiar el `origin` a la dirección SSH.
- **Cambiar la llave:** repite los pasos 5, 6 y 8, y borra la línea vieja de `authorized_keys`.
- **Apagar el despliegue automático:** GitHub → Actions → *Desplegar* → `···` → **Disable workflow**.

---

## 7. Cuando algo falla

Empieza siempre por el estado general:

```bash
systemctl is-active nginx postgresql redis-server dra-lina-api dra-lina-web; df -h /; free -h
```

| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| El navegador no conecta | Nginx caído, firewall, DNS, VPS apagado | `systemctl status nginx`; `sudo ufw status`; en hPanel, que el VPS esté encendido. |
| **502 Bad Gateway** | Nginx funciona pero `dra-lina-web` o `dra-lina-api` no responde | `systemctl status dra-lina-web dra-lina-api`, y sus logs. Suele ser un error al arrancar tras una actualización. |
| **504 Gateway Timeout** en la IA | La llamada a Claude superó los 200 s de Nginx | Reintenta. Si se repite, revisa `journalctl -u dra-lina-api` y el estado de la API de Anthropic. |
| **500** en alguna acción | Error en el código de Flask | `journalctl -u dra-lina-api -p err --since "10 min ago"`: el traceback dice qué fue. |
| La API no arranca: `Faltan variables de entorno obligatorias` | Falta `SECRET_KEY`, `JWT_SECRET_KEY`, `DATABASE_URL` o `CORS_ORIGINS` | Revisa `backend.env` y reinicia. |
| La API no arranca: error de conexión a la base | PostgreSQL caído o contraseña cambiada | `systemctl status postgresql`; prueba `psql -h localhost -U dra_lina -d dra_lina`. |
| El login dice error de red o CORS | `CORS_ORIGINS` no coincide con la dirección de la web | Debe ser exactamente `https://TU_DOMINIO,https://www.TU_DOMINIO`. |
| Todos los visitantes quedan bloqueados por "demasiadas peticiones" | `PROXY_COUNT` mal puesto: la API ve a todos con la misma IP | Debe ser `1` (solo Nginx delante de Flask). |
| El editor del blog dice que la IA no está disponible | Falta `ANTHROPIC_API_KEY`, clave inválida o sin saldo | Revisa la clave y el saldo en Claude Console; reinicia la API tras cambiarla. |
| Solo falla la imagen del blog | `OPENAI_API_KEY` | Igual que la anterior, en la consola de OpenAI. |
| El bot de WhatsApp no responde | Servicio caído, variables incompletas, token de Meta vencido o tarjeta de Meta rechazada | `systemctl status dra-lina-worker`; `journalctl -u dra-lina-api -u dra-lina-worker --since "1 hour ago" \| grep -i whatsapp`: dice qué variable falta o el código de error de Meta. |
| El aviso de certificado vencido | Falló la renovación | `sudo certbot renew` y lee el error (a menudo, DNS o puerto 80 cerrado). |
| Disco lleno | Logs, copias o imágenes | `sudo du -sh /var/log /var/backups/dra-lina /srv/dra-lina/Backend/static`; `sudo journalctl --vacuum-time=90d`. |
| `npm run build` muere sin mensaje claro | Memoria insuficiente | `free -h`; añade swap: `sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile` (y agrégalo a `/etc/fstab` para que dure). |

Si sospechas un acceso indebido o una fuga de datos, no borres nada y sigue [`docs/procedimiento-incidentes.md`](procedimiento-incidentes.md): hay plazos legales para avisar.

---

## 8. Seguridad del día a día

- Entra siempre con llave SSH y con el usuario `admin`, nunca como `root`.
- No compartas ni pegues en chats el contenido de `/etc/dra-lina/`. Si una clave se filtra, cámbiala en su consola (Anthropic, OpenAI) o en el servidor y reinicia la API. Si es `JWT_SECRET_KEY`, cambiarla cierra todas las sesiones del panel, que es lo que conviene.
- Firewall: `sudo ufw status` debe mostrar solo `OpenSSH` (22) y `80,443`. No abras 5000, 3000, 5432 ni 6379.
- Revisa de vez en cuando los intentos de entrada por SSH: `journalctl -u ssh --since today | grep -c "Invalid user"`. Si son muchos, instala `fail2ban` (`sudo apt install fail2ban`), que los bloquea solo.
- No edites código directamente en el servidor: cambia el repositorio, súbelo a `master` y actualiza (6.1). Así `git pull` nunca choca y todo queda registrado.
- Antes de cada actualización importante, corre `pip-audit -r requirements.txt` y `npm audit` en tu equipo.

---

## 9. Chuleta

```bash
# Entrar
ssh admin@IP_VPS
sudo -iu dra-lina
cd /srv/dra-lina/Backend && set -a && . /etc/dra-lina/backend.env && set +a

# Estado
systemctl is-active nginx postgresql redis-server dra-lina-api dra-lina-web
systemctl list-timers 'dra-lina*'
df -h /; free -h

# Logs
journalctl -u dra-lina-api -f
journalctl -u dra-lina-api -p err --since today
sudo tail -n 50 /var/log/nginx/error.log

# Desplegar a mano (normalmente lo hace GitHub Actions)
sudo -iu dra-lina /srv/dra-lina/deploy/deploy.sh
cat /srv/dra-lina/.deploy-state/ok-sha     # último commit desplegado

# Reiniciar
sudo systemctl restart dra-lina-api dra-lina-web
sudo nginx -t && sudo systemctl reload nginx

# Administradores del panel (como dra-lina, con variables cargadas)
.venv/bin/flask create-admin --username NOMBRE
.venv/bin/flask create-admin --username NOMBRE --reset-password

# Base de datos
psql -h localhost -U dra_lina -d dra_lina

# Copias
ls -lh /var/backups/dra-lina
sudo systemctl start dra-lina-backup
```

---

## 10. Anexo: archivos de configuración instalados

Así quedaron en el servidor al desplegar. Si alguno se pierde o hay que reinstalar el VPS, se recrean con este contenido (reemplazando `TU_DOMINIO`).

### `/etc/systemd/system/dra-lina-api.service`

```ini
[Unit]
Description=dra-lina: API Flask (gunicorn)
After=network.target postgresql.service redis-server.service

[Service]
User=dra-lina
Group=dra-lina
WorkingDirectory=/srv/dra-lina/Backend
EnvironmentFile=/etc/dra-lina/backend.env
ExecStart=/srv/dra-lina/Backend/.venv/bin/gunicorn --workers 2 --threads 4 --timeout 180 --bind 127.0.0.1:5000 wsgi:app
Restart=always
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=multi-user.target
```

`--timeout 180` es necesario por las llamadas de IA; con el valor por defecto (30 s) gunicorn las cortaría.

### `/etc/systemd/system/dra-lina-web.service`

```ini
[Unit]
Description=dra-lina: web Next.js
After=network.target dra-lina-api.service

[Service]
User=dra-lina
Group=dra-lina
WorkingDirectory=/srv/dra-lina/frontend
Environment=NODE_ENV=production
Environment=INTERNAL_API_URL=http://127.0.0.1:5000
# Carpeta de compilación activa (la escribe deploy/deploy.sh); sin el archivo, usa .next
EnvironmentFile=-/srv/dra-lina/.deploy-state/next-dist.env
ExecStart=/usr/bin/npm run start -- -H 127.0.0.1 -p 3000
Restart=always
NoNewPrivileges=true

[Install]
WantedBy=multi-user.target
```

### `/etc/nginx/sites-available/dra-lina`

Versión antes de certbot. Certbot le añade después el bloque de HTTPS (`listen 443 ssl`) y la redirección de HTTP a HTTPS.

```nginx
server {
    listen 80;
    server_name TU_DOMINIO www.TU_DOMINIO;
    client_max_body_size 10m;
    server_tokens off;

    # API directo a Flask (las llamadas de IA tardan hasta 3 min)
    location /api/ {
        proxy_pass http://127.0.0.1:5000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 200s;
    }

    # Todo lo demás, a Next.js
    location / {
        proxy_pass http://127.0.0.1:3000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

### `/etc/dra-lina/backend.env` (solo los nombres; los valores están en el servidor)

```ini
FLASK_APP=wsgi.py
SECRET_KEY=
JWT_SECRET_KEY=
DATABASE_URL=postgresql+psycopg2://dra_lina:CLAVE@localhost:5432/dra_lina
CORS_ORIGINS=https://TU_DOMINIO,https://www.TU_DOMINIO
REDIS_URL=redis://localhost:6379/0
PROXY_COUNT=1
CLINIC_TIMEZONE=America/Bogota
GENERATED_IMAGES_DIR=/srv/dra-lina/Backend/static/generated_images
ANTHROPIC_API_KEY=
OPENAI_API_KEY=
PRIVACY_POLICY_VERSION=
PRIVACY_EFFECTIVE_DATE=
PRIVACY_CONTROLLER_DOCUMENT=
PRIVACY_CONTACT_EMAIL=
PRIVACY_CONTACT_PHONE=
PRIVACY_HOSTING_PROVIDER=
```

Permisos: `root:dra-lina`, modo `640`. Qué es cada variable: [`README.md`](../README.md#4-ejecución) y [`deploy/README.md`](../deploy/README.md).
