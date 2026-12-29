# Plan: pasar el generador de blogs a Claude (opción A, con bases para la B)

Estado: **implementado en la rama `feat/ia-claude`** (redactado y aprobado el 2026-12-15; detalle en `docs/auditoria-agente-ia.md`, sección 8). Comparación de las opciones A y B: https://claude.ai/artifact/1BtRt5JodcBtVJhtw8UNQh

## Contexto para retomar

- Auditoría del módulo de IA: `docs/auditoria-agente-ia.md` (hallazgos C1…B7, más A7 y M8).
- C1 y C5 ya están corregidos en la rama `fix/blog-edicion-y-revision` (commit `0d4524d`, subida a GitHub, sin PR). Esa rama nació de `feat/e2e-playwright`, que tampoco está en `master`.
- Reglas del módulo: skill `.claude/skills/contenido-salud-ia/SKILL.md`. Auditor: agente `.claude/agents/auditor-ia-blog.md`.
- Hoy `Backend/.env` no tiene claves de IA con valor (OpenAI, Gemini y SerpAPI vacías o sin definir).
- Decisión de la persona usuaria: **no perder el flujo actual del editor**. Por eso se eligió A (cambiar solo el motor) frente a B (reestructurar), dejando A preparada para llegar a B por partes.

## Objetivo

La doctora sigue usando el mismo flujo: Investigar → panel de investigación → Generar borrador → menú IA por bloque → Imagen → SEO → Guardar o publicar. El texto y la búsqueda pasan a Claude. Toda llamada a Claude pasa por un solo punto, ubicado donde lo pondría la opción B.

**Rama:** `feat/ia-claude`, creada desde `fix/blog-edicion-y-revision`, para un PR aparte y fácil de revertir.

## 1. Base común (la parte de B que se adelanta)

Paquete nuevo `Backend/app/services/ai/`:

| Archivo | Qué contiene | Para qué sirve en B |
|---|---|---|
| `client.py` | El cliente del SDK `anthropic`, creado una sola vez, y las funciones `create()` y `parse()` (salida estructurada, `client.messages.parse(output_format=...)` → `parsed_output`). Ahí se fijan el esfuerzo (`output_config.effort`), la espera máxima (150 s), los reintentos y el manejo de `pause_turn` y `refusal` (comprobar `stop_reason` antes de leer `content`). | B mueve aquí las funciones sin tocar cómo se llama a Claude |
| `errors.py` | `AIUnavailable`: la excepción única para "la IA no pudo responder" | B la usa en todas las rutas para responder 502 (A4) |
| `models.py` | La lista de modelos permitidos y el modelo por defecto, leídos de la configuración. `resolve_model(nombre)` devuelve el modelo válido o lanza error. | B quita el selector (M5) |
| `search.py` | La búsqueda web (`web_search_20260318`, `max_uses: 5`, `allowed_domains` con los dominios de salud confiables) y `extract_sources()`, que saca título y URL de los bloques `web_search_tool_result` (un error llega como objeto, no como lista) | B la reutiliza tal cual |
| `prompts.py` | Los prompts actuales, movidos sin cambios, más la regla "usa solo las fuentes encontradas" | B añade aquí las reglas médicas (M1) |

**Configuración** en `app/config.py`, con valores por defecto:

| Variable | Valor por defecto |
|---|---|
| `AI_TEXT_MODEL` | `claude-opus-5-5` |
| `AI_TEXT_MODELS` | `claude-opus-5-5,claude-sonnet-5-5` |
| `AI_TRUSTED_DOMAINS` | `who.int, paho.org, minsalud.gov.co, ins.gov.co, nih.gov, cdc.gov, medlineplus.gov` |

**Rechazos:** si Claude rechaza una petición, la API la reintenta con otro modelo (beta `server-side-fallback-2026-07-01` con `fallbacks: "default"`). Va dentro de `client.py`, así que vale para todas las llamadas. Si el SDK instalado no lo admite en `parse()`, se deja solo en `create()` y se avisa.

**Thinking:** se omite el parámetro, porque Opus 5.5 trabaja siempre en modo adaptativo (`disabled` responde 400). El esfuerzo por defecto de Opus 5.5 es `medium`; se fija de forma explícita en cada llamada.

## 2. El "motor" cambia; las funciones no

Los nombres, parámetros y respuestas de las funciones se quedan iguales. Las rutas, Celery y el editor siguen funcionando sin cambios.

- **`utils/llm_config.py`:** queda como un puente a `app/services/ai/client.py`. Se quitan los clientes de LangChain para OpenAI y Gemini.
- **`utils/research_graph.py`:** el grafo y sus 3 pasos se quedan.
  - **Planificar:** salida estructurada con una lista de hasta 3 búsquedas (corrige M2).
  - **Buscar:** una llamada con la búsqueda web de Claude para las 3 preguntas. Si no hay resultados, lanza `AIUnavailable`. Se eliminan SerpAPI y el "imagina que buscaste" (corrige C4).
  - **Sintetizar:** salida estructurada con `ResearchResult`. Las referencias las pone el código con los resultados reales y descarta las que escriba el modelo (corrige C4).
- **`utils/ai_services.py`:**
  - `research_topic` ya no tiene el respaldo que inventaba: si la búsqueda falla, lanza `AIUnavailable`.
  - `generate_blog_draft`, `refine_block_content` y `generate_seo_metadata` pasan a `client.parse()` y `client.create()`, con los prompts de `prompts.py`.
  - `generate_featured_image` no cambia: sigue con OpenAI.
  - Los demás errores se siguen devolviendo como hoy (A4 queda para B).
- **`routes/api_v1/ai.py`:**
  - `/ai/research` responde 502 con un mensaje claro si hay `AIUnavailable`.
  - Las rutas de texto validan el modelo con `resolve_model`: uno no permitido responde 400, y si no llega ninguno se usa el de la configuración (corrige A3).
- **`app/tasks.py`:** los valores por defecto `gpt-5.2` pasan a "modelo de la configuración".

## 3. Frontend (lo mínimo)

- **`frontend/app/(admin)/posts/[id]/page.tsx`:**
  - `AI_MODELS` muestra "Claude Opus 5.5" (`claude-opus-5-5`, el valor por defecto) y "Claude Sonnet 5.5" (`claude-sonnet-5-5`).
  - `handleImage` deja de enviar el modelo de texto (corrige A6) y los textos de carga ya no dicen "DALL-E".
- **`frontend/lib/api.ts`:**
  - `request()` acepta un tiempo de espera por llamada (hoy fijo en 30 s en el navegador); las de IA esperan 180 s (corrige A7).
  - Los valores por defecto `gpt-4o` se quitan.

## 4. Dependencias y despliegue

- **Dependencias:** se añade `anthropic` a `Backend/requirements.in` y se regenera con `.venv/bin/pip-compile requirements.in -o requirements.txt`. Después, `pip-audit`.
  - `langchain`, `langgraph`, `openai` y `google-genai` se quedan: el grafo y la imagen todavía los usan. B los quita.
- **Despliegue:**
  - En `deploy/README.md`: gunicorn con `--timeout 180` y la variable `ANTHROPIC_API_KEY`.
  - En `Backend/.env`, una línea `ANTHROPIC_API_KEY=` vacía para que la complete la persona usuaria. En su equipo también sirve `ant auth login`. Si Claude Code avisa que su `/login` está por vencer, hay que correr `/login` antes de seguir.

## 5. Pruebas (también la red de seguridad para B)

- **Simulador de Claude en `Backend/tests/conftest.py`:** un cliente falso con respuestas armadas (bloques de texto, resultados de búsqueda, salida estructurada, `pause_turn` y `refusal`).
- **`Backend/tests/test_ai_claude.py`:**
  - Las referencias salen solo de los resultados de búsqueda, aunque el modelo invente otras.
  - Una búsqueda sin resultados hace que `/ai/research` responda 502, sin contenido inventado.
  - Un modelo no permitido responde 400, y sin modelo se usa el de la configuración.
  - Una pausa de la búsqueda se continúa hasta terminar.
  - Un rechazo lanza `AIUnavailable`.
- **Contrato de las respuestas:** `/ai/research`, `/ai/generate-draft` y `/ai/refine-block` deben devolver las mismas claves que hoy espera el editor.
- **Suites completas:** `.venv/bin/python -m pytest -q` en `Backend/` y `npx playwright test` en `frontend/`.
- **Prueba real con Claude:** solo con la clave puesta y el visto bueno de la persona usuaria, porque cuesta dinero.

## 6. Documentación

- **Skill `contenido-salud-ia`:** reemplazar SerpAPI por la búsqueda de Claude y anotar el paquete `app/services/ai/`.
- **`docs/auditoria-agente-ia.md`:** marcar C4, M2, A3, A6 y A7 como corregidos y listar lo que falta para B.

**Tiempo estimado:** de medio día a un día. **Al terminar:** pasar el agente `auditor-ia-blog` y hacer un commit aparte.

## Lo que queda para B (ya preparado)

- ~~502 en las demás rutas (A4).~~ Hecho el 2026-12-29.
- ~~Reglas médicas en `prompts.py` y palabras clave al borrador (M1, M6).~~ Hecho el 2026-12-29.
- Quitar el selector, porque `models.py` ya existe (M5).
- Pasar las funciones de `utils/` a `app/services/ai/` y borrar LangChain, LangGraph y el puente con `sys.path` en `app/services/ai_service.py` (B1–B3).
- Decidir qué hacer con la imagen (C2, C3).
