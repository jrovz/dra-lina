# Dra. Lina Web Platform

Plataforma web para la Dra. Lina, desarrollada con una API en **Flask** y una web en **Next.js**. Esta aplicación gestiona citas médicas y cuenta con un **Estudio de Contenido impulsado por IA** para la generación automatizada de artículos de blog educativos sobre salud familiar.

## 🚀 Características Principales

*   **Gestión de Citas**: Sistema de reservas para pacientes (lógica en `Backend/app/services/booking.py`). Cada médico puede tener varias franjas por día; los festivos nacionales se cierran solos (salvo para quien atienda en festivo), y desde el panel se bloquean fechas, se reprograman citas y se registran las que piden por teléfono o en el consultorio (`Backend/app/services/new_appointment.py`). SICME (la historia clínica del consultorio) no documenta API de agenda ni importación de citas: el panel muestra los datos listos para copiar y lleva la cuenta de qué citas falta registrar, mover o cancelar allá (`Backend/app/services/sicme.py`).
*   **Bot de WhatsApp** (apagado hasta configurarlo): informa de servicios, precios, horarios y cupos, y envía el enlace de reserva; no crea citas ni da consejos médicos (`Backend/app/services/whatsapp/`). Plan en [`docs/plan-chatbot-whatsapp.md`](docs/plan-chatbot-whatsapp.md); instalación en [`deploy/README.md`](deploy/README.md), sección 7.
*   **Gestión de Contenidos (Blog)**: Editor de blog con soporte de IA.
*   **Agente de Investigación IA**: Utiliza **LangChain** y **LangGraph** para investigar temas médicos, generar estructuras y redactar borradores completos.
*   **Generación de Imágenes**: Integración con DALL-E 3 y Google Imagen 3.
*   **Admin Panel**: Panel administrativo seguro para gestionar el sitio.

## 🛠️ Stack Tecnológico

*   **Backend**: Python, Flask, SQLAlchemy.
*   **Base de Datos**: PostgreSQL.
*   **IA & Agentes**:
    *   **LangChain**: Orquestación de LLMs y Structured Output.
    *   **LangGraph**: Flujos de trabajo agénticos (Investigación Profunda).
    *   **Modelos**: GPT-4o / DALL-E 3 (OpenAI) y Gemini 2.0 Flash (Google).

## ⚙️ Configuración e Instalación

### 1. Requisitos Previos
*   Python 3.10+
*   PostgreSQL

### 2. Instalación

Clona el repositorio y crea un entorno virtual en `Backend/` (Python 3.12):

```bash
git clone https://github.com/jrovz/dra-lina
cd dra-lina/Backend
python -m venv .venv
source .venv/bin/activate     # Mac/Linux
# .\.venv\Scripts\activate   # Windows
```

Instala las dependencias con las versiones fijadas:

```bash
pip install -r requirements.txt        # producción
pip install -r requirements-dev.txt    # desarrollo: pytest, pip-tools, pip-audit
```

Las dependencias directas se declaran en `requirements.in` / `requirements-dev.in`;
los `.txt` son archivos de bloqueo generados con `pip-compile` y no se editan a mano.

### 3. Configuración (.env)

Crea un archivo `.env` en la raíz del proyecto con las siguientes variables:

```env
SECRET_KEY=tu_clave_secreta
DATABASE_URL=postgresql://usuario:password@localhost:5432/dra_lina_db

# Configuración de Correo (Flask-Mail)
MAIL_SERVER=smtp.gmail.com
MAIL_PORT=587
MAIL_USE_TLS=True
MAIL_USERNAME=tu_correo@gmail.com
MAIL_PASSWORD=tu_app_password

# --- API Keys para Inteligencia Artificial ---
# Requerido para generación de texto/imágenes con OpenAI
OPENAI_API_KEY=sk-proj-...

# Requerido para Gemini y LangGraph Agents
GEMINI_API_KEY=AIzaSy...
```

### 4. Ejecución

El backend es una API JSON (`Backend/`) y la web es la app Next.js (`frontend/`).

Variables obligatorias en producción (la app no arranca sin ellas): `SECRET_KEY`, `JWT_SECRET_KEY`,
`DATABASE_URL` y `CORS_ORIGINS`. Sin `FLASK_ENV` se usa la configuración de producción;
en local pon `FLASK_ENV=development` en `Backend/.env`.

Desde `Backend/`:

```bash
flask db upgrade          # crea o actualiza las tablas
flask create-admin        # crea el usuario administrador (pide la contraseña, mínimo 12 caracteres)
python seed_data.py       # opcional, solo desarrollo: servicios, médicos, horarios y artículos de ejemplo
flask run --debug         # API en http://localhost:5000
```

Otras variables: `CLINIC_TIMEZONE` (por defecto `America/Bogota`; las citas se guardan en esa hora local),
`BOOKING_MAX_DAYS_AHEAD` (días de antelación máxima al reservar en línea, por defecto 90),
`BOOKING_MAX_ACTIVE_PER_PATIENT` (citas futuras activas por documento en la reserva en línea, por defecto 3)
y `PROXY_COUNT`, el número de proxies de confianza delante de Flask (Next.js, Nginx) para que los límites
de peticiones usen la IP real del cliente. En local vale 1 (el proxy de `next dev`); en producción ajústalo
a tu despliegue y no lo subas si Flask queda expuesto directamente.

**Protección de datos (Ley 1581).** La página `/privacidad` se arma con estas variables; las vacías salen
como «pendiente» (ver `docs/plan-habeas-data.md`):

| Variable | Para qué |
|---|---|
| `PRIVACY_POLICY_VERSION` | Versión vigente de la política; cada autorización la registra. Súbela al cambiar el texto. Si contiene `borrador`, la página lo avisa. |
| `PRIVACY_EFFECTIVE_DATE` | Fecha de vigencia (`AAAA-MM-DD`). |
| `PRIVACY_CONTROLLER_NAME`, `PRIVACY_CONTROLLER_DOCUMENT` | Responsable del tratamiento y su cédula o NIT. |
| `PRIVACY_CONTACT_ADDRESS`, `PRIVACY_CONTACT_EMAIL`, `PRIVACY_CONTACT_PHONE` | Contacto para consultas y reclamos sobre datos. |
| `PRIVACY_HOSTING_PROVIDER` | Proveedor y país del servidor (encargado del tratamiento). |
| `PATIENT_RETENTION_MONTHS` | Meses sin citas tras los que se anonimiza un paciente (por defecto 24). |
| `LOG_RETENTION_DAYS`, `BACKUP_RETENTION_DAYS` | Días que se guardan los logs del servidor (90) y las copias de seguridad (30). La política los publica: deben coincidir con la configuración del VPS (`deploy/`). |

`flask purge-personal-data` anonimiza a los pacientes sin citas dentro de `PATIENT_RETENTION_MONTHS` y borra los tokens revocados caducados (`--dry-run` para ver cuántos serían). En el VPS corre cada mes con un timer de systemd; las copias cifradas, la retención de logs y su instalación están en [`deploy/README.md`](deploy/README.md) (el manejo diario del servidor, en [`docs/guia-servidor.md`](docs/guia-servidor.md)), y el procedimiento ante fugas de datos en [`docs/procedimiento-incidentes.md`](docs/procedimiento-incidentes.md).

`flask create-admin --reset-password` cambia la contraseña de un administrador existente.
Para uso no interactivo (CI, pruebas e2e) la contraseña se puede pasar en `ADMIN_PASSWORD`.

Desde `frontend/`:

```bash
npm install
npm run dev               # web en http://localhost:3000 (proxy de /api al backend)
```

### 5. Pruebas

Backend (desde `Backend/`, con `requirements-dev.txt` instalado):

```bash
python -m pytest
```

Pruebas end-to-end con Playwright (desde `frontend/`). Requieren el entorno virtual del backend en `Backend/.venv` y, la primera vez, el navegador de Playwright (~300 MB en `~/.cache/ms-playwright`):

```bash
npx playwright install --only-shell chromium   # solo la primera vez
npm run test:e2e
```

Cada ejecución levanta su propio backend (puerto 5002) con una base SQLite nueva en `Backend/instance/e2e-playwright.db`, los datos de `seed_data.py` y un administrador con contraseña aleatoria; y una compilación de producción del frontend (puerto 3200, en `.next-e2e`). No toca los servidores de desarrollo ni su base de datos. Los puertos se cambian con `E2E_API_PORT` y `E2E_WEB_PORT`.

Cubren: la reserva de un adulto paso a paso, la de un menor con su responsable legal desde la portada, la validación del formulario, una hora que otra persona toma antes de confirmar, el acceso y la sesión del panel, y el menú en el celular. Si algo falla, `npx playwright show-report` abre el informe con capturas y trazas.

## 🤖 Módulos de IA (`utils/`)

El núcleo de inteligencia artificial ha sido refactorizado para usar patrones robustos:

*   **`ai_services.py`**: Fachada principal. Expone funciones como `generate_blog_draft` y `research_topic`.
*   **`research_graph.py`**: Implementación de un agente en **LangGraph** que planifica, busca (simulado por ahora) y sintetiza información.
*   **`llm_config.py`**: Configuración centralizada de modelos.
*   **`schemas.py`**: Modelos Pydantic para validar estrictamente las salidas de la IA (JSON outputs).

## 🤝 Contribuir

1.  Usa siempre el entorno virtual.
2.  Si añades una dependencia, agrégala a `Backend/requirements.in` y regenera el bloqueo con `pip-compile requirements.in -o requirements.txt`. Antes de desplegar, ejecuta `pip-audit -r requirements.txt` y `npm audit` en `frontend/`.
3.  Para nuevas funcionalidades de IA, sigue la guía en `.agent/skills/langchain-langgraph-expert`.
