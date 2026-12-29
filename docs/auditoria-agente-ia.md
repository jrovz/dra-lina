# Auditoría del agente de IA del blog

Revisión del 2026-12-11 sobre `master` (`8be4972`). Solo lectura: no se cambió código.

## 1. Resumen

El "estudio de IA" del panel está pensado para que la doctora escriba artículos de salud con ayuda: investigar un tema, generar un borrador por bloques, reescribir párrafos, crear una imagen y revisar el SEO.

La estructura de pantalla es buena (editor por bloques, panel de investigación, análisis SEO), pero **hoy no está lista para usarse en producción**:

1. **No funciona de punta a punta.** La imagen por defecto usa DALL-E 3, que OpenAI retiró el 12 de mayo de 2026. Los modelos de Gemini del selector (`gemini-3-pro`, `gemini-3-flash`) no existen con ese nombre. Las llamadas son síncronas y la investigación hace hasta 5 llamadas al modelo seguidas: con el tiempo límite por defecto de gunicorn (30 s), lo más probable es que se corten.
2. **Editar un artículo existente lo borra.** El editor no carga el artículo: abre vacío y "Guardar cambios" reemplaza el contenido publicado.
3. **La "investigación profunda" puede inventar.** Sin la clave de SerpAPI, el agente le pide al modelo que *imagine* lo que encontraría en Google, y las referencias pueden ser generadas por el modelo. Ese material termina como "Fuentes" con URLs en un artículo médico firmado por la doctora.
4. **Los artículos se publican sin revisión.** "Publicado" viene marcado por defecto y el botón dice "🚀 Publicar". Nada obliga a que la doctora lea el texto antes de que salga.

La raíz común es un malentendido de diseño: se construyó como un generador de contenido SEO genérico con un "agente" de LangGraph, cuando lo que necesita un consultorio médico es un **asistente de redacción con fuentes verificables y revisión humana obligatoria**.

## 2. Para qué está pensado

Flujo previsto desde el panel (`/posts/new`):

1. La doctora escribe un tema y elige un modelo (GPT-5.2, GPT-5 Mini, Gemini 3 Pro, Gemini 3 Flash).
2. **🔍 Investigar:** el agente busca en la web y devuelve puntos clave, preguntas frecuentes, palabras clave SEO y referencias.
3. **✍️ Borrador:** genera un artículo de 800–1200 palabras en bloques (títulos, párrafos, listas, citas), usando la investigación.
4. **🎨 Imagen:** genera una imagen destacada.
5. En cada bloque, un menú de IA: expandir, resumir, tono formal, tono cercano, "científico".
6. **📊 SEO:** puntaje por número de palabras, longitud del título y presencia de las palabras clave.
7. Guardar: el editor convierte los bloques a HTML, el backend lo sanea y lo publica en `/blog`.

## 3. Cómo está construido

```
Panel (Next.js)                         Backend (Flask)
app/(admin)/posts/[id]/page.tsx
  ├─ aiResearch ──────────► POST /api/v1/ai/research ─────► utils/ai_services.research_topic
  │                                                          └─ utils/research_graph (LangGraph)
  │                                                               planner → searcher → synthesizer
  │                                                               (LLM)     (SerpAPI o LLM "imagina")  (LLM, salida estructurada)
  ├─ aiGenerateDraft ─────► POST /api/v1/ai/generate-draft ─► generate_blog_draft (LLM, BlogDraftSchema)
  ├─ aiRefineBlock ───────► POST /api/v1/ai/refine-block ───► refine_block_content (LLM)
  ├─ aiGenerateImage ─────► POST /api/v1/ai/generate-image ─► generate_featured_image (DALL-E 3 o Gemini)
  ├─ aiSeoAnalyze ────────► POST /api/v1/ai/seo-analyze ────► analyze_seo (reglas, sin IA)
  └─ createPost/updatePost► POST/PUT /api/v1/admin/posts ───► sanitize_html → BlogPost

Ruta asíncrona (no usada por el panel):
  {"async": true} → app/tasks.py (Celery + Redis) → GET /api/v1/tasks/<id>
```

| Archivo | Papel |
|---|---|
| `Backend/utils/ai_services.py` | Las seis funciones: investigar, borrador, metadatos SEO, refinar, imagen, análisis SEO |
| `Backend/utils/research_graph.py` | Grafo LangGraph de 3 nodos (planificar, buscar, sintetizar) |
| `Backend/utils/llm_config.py` | Elige `ChatOpenAI` o `ChatGoogleGenerativeAI` según el nombre del modelo |
| `Backend/utils/schemas.py` | Esquemas Pydantic de la salida estructurada |
| `Backend/app/services/ai_service.py` | Reexporta `utils/` con un truco de `sys.path` |
| `Backend/app/routes/api_v1/ai.py` | Endpoints, solo admin, con límite por hora |
| `Backend/app/tasks.py`, `Backend/celery_app.py`, `routes/api_v1/tasks_status.py` | Versión asíncrona con Celery |
| `frontend/app/(admin)/posts/[id]/page.tsx` | Editor por bloques y botones de IA |

Dependencias: LangChain 1.6, LangGraph 1.3, langchain-openai 1.8, langchain-google-genai 4.6, openai 3.66, google-genai 3.9, Celery 5.7, Redis. No hay ningún test del agente.

## 4. Hallazgos

Severidad: **Crítico** = rompe la función o puede publicar algo dañino; **Alto** = error real con impacto visible; **Medio** = defecto o riesgo acotado; **Bajo** = calidad o mantenimiento.

### Críticos

**C1. Editar un artículo lo sobrescribe con contenido vacío o nuevo.**
`frontend/app/(admin)/posts/[id]/page.tsx` nunca pide el artículo al backend: no hay ninguna consulta que cargue título, bloques, imagen ni referencias. Al abrir "Editar" desde la lista, el editor aparece vacío. Si la doctora escribe algo y pulsa "Guardar cambios", `updatePost` (línea 292) reemplaza el contenido, el título, la categoría y las referencias del artículo publicado. Además, el HTML guardado no se puede volver a convertir en bloques: no existe esa conversión.

**C2. La imagen por defecto no funciona: DALL-E 3 fue retirado.**
`utils/ai_services.py:288` llama a `dall-e-3`. La propia librería `openai` instalada indica que `dall-e-2` y `dall-e-3` se retiraron el 12 de mayo de 2026 (y `gpt-image-1` el 23 de octubre de 2026). Todas las imágenes generadas con un modelo de OpenAI fallan.

**C3. La ruta de Gemini para imágenes está mal construida.**
`utils/ai_services.py:262-266` usa `gemini-3-flash`, un modelo de texto, y pide `response_mime_type: image/png`, que sirve para formatos de texto como JSON y no para imágenes. Generar imágenes con Gemini requiere un modelo de imagen (por ejemplo `gemini-3-pro-image` o `gemini-3.1-flash-image`) y `response_modalities=["IMAGE"]`. Por eso esta ruta tampoco devuelve imagen.

**C4. La "investigación" inventa contenido y fuentes.**
- Sin `SERP_API_KEY`, o si SerpAPI falla, `research_graph.py:89-98` le pide al modelo: *"Imagina que buscaste '…' en Google"*. El resultado es texto inventado que se presenta como investigación.
- Si SerpAPI responde con error (cuota agotada, clave inválida), `research_graph.py:67` no revisa el estado. `organic_results` llega vacío y el sintetizador trabaja sin información real.
- `ResearchResult.references` lo llena el modelo en `synthesize_node` (línea 132). Las referencias reales solo se usan si el modelo no devuelve ninguna (línea 136). El modelo puede devolver títulos y URLs que no existen.
- `generate_blog_draft` (líneas 138-139) ordena incluir esas fuentes, con URLs, al final del artículo.

En un blog médico esto es grave: un artículo firmado por la doctora puede citar estudios o páginas inexistentes.

**C5. Los artículos generados se publican sin revisión obligatoria.**
`isPublished` arranca en `true` (`page.tsx:86`) y el botón de guardar un artículo nuevo dice "🚀 Publicar". El prompt (`ai_services.py:122`) hace que el modelo escriba *como* "la Dra. Lina, una reconocida especialista". No hay estado de borrador, ni aviso de que el texto lo generó una IA, ni ninguna señal de que la doctora lo revisó. Para contenido de salud, las reglas de ética médica y de publicidad en salud en Colombia exigen que la médica responda por lo publicado ⚖️. Al menos, debe leerlo y aprobarlo.

### Altos

**A1. Las llamadas son síncronas y no caben en el tiempo límite de gunicorn.**
El panel nunca envía `async: true`. Cada clic espera la respuesta completa:
- la investigación hace 1 llamada para planificar, 3 búsquedas (que son llamadas al modelo si no hay SerpAPI) y 1 síntesis estructurada;
- el borrador pide 800–1200 palabras con salida estructurada.

Con modelos de razonamiento como GPT-5.2, cada paso puede tardar decenas de segundos. Gunicorn corta a los 30 s por defecto y el repositorio no define otro valor. El usuario vería un error 502 sin explicación.

**A2. La ruta asíncrona con Celery está a medio hacer.**
- El panel no la usa, pero exige desplegar Redis y un worker de Celery.
- `tasks_status.py:288` usa `AsyncResult(task_id)` sin la app de Celery configurada. En un proceso de gunicorn que no haya importado `celery_app`, la app por defecto no tiene backend de resultados y no puede leer el estado.
- Un id de tarea inexistente devuelve `PENDING` para siempre.
- Importar `app.tasks` dentro de una petición ejecuta `celery_app.py:34`, que crea una segunda aplicación Flask completa.

**A3. Los nombres de los modelos de Gemini no son válidos.**
El selector ofrece `gemini-3-pro` y `gemini-3-flash` (`page.tsx`), y `llm_config.py:35` usa `gemini-3-pro` cuando no reconoce el modelo. Las librerías instaladas solo conocen `gemini-3-pro-preview` y `gemini-3-flash-preview` para esa generación, y ya hay versiones más nuevas (3.1, 3.5…). Los modelos de OpenAI del selector (`gpt-5.2`, `gpt-5-mini`) sí existen.

**A4. Los errores se devuelven como si fueran contenido.**
- `generate_blog_draft` (líneas 148-152): si falla, responde 200 con un borrador cuyo único párrafo es `"Error al generar contenido: <excepción>"`.
- La investigación de respaldo (líneas 68-73): mete el error como un "punto clave".
- `generate_seo_metadata` devuelve un resultado vacío sin registrar el error.

Consecuencias:
- el editor reemplaza los bloques de la doctora por el mensaje de error (tras confirmar);
- ese mensaje puede publicarse;
- el texto de la excepción, que en errores de OpenAI incluye parte de la clave, llega al navegador.

**A5. Las referencias se ven como JSON en la página pública.**
El editor guarda `references` como `JSON.stringify(array)` (`page.tsx:290`). `app/blog/[slug]/page.tsx:72-77` lo muestra tal cual, así que el lector ve `[{"title":"…","url":"…","snippet":"…"}]`. Además, el prompt también pone las referencias dentro del cuerpo, así que salen dos veces.

**A6. La imagen usa el modelo de texto elegido.**
`handleImage` envía el modelo del selector (`gpt-5.2`, `page.tsx:226`) como modelo de imagen. Con cualquier modelo de OpenAI se va a DALL-E (C2), y con uno de Gemini, a la ruta rota (C3). Los textos de carga dicen siempre "DALL-E".

### Medios

**M1. Los prompts no tienen reglas de seguridad médica.**
- Ningún prompt prohíbe dar dosis, diagnósticos o tratamientos concretos.
- Ninguno pide recomendar consultar al médico, preferir fuentes confiables (Ministerio de Salud, OMS, OPS, guías colombianas) ni evitar cifras sin fuente.
- La acción "Científico" pide literalmente *"Añade enfoque científico y datos precisos"* (`ai_services.py:193`), lo que invita al modelo a inventar estadísticas.
- No se usa el contexto de la doctora: Rovira, medicina familiar, ecografía, control prenatal.

**M2. El planificador interpreta mal las respuestas del modelo.**
`research_graph.py:38` toma las 3 primeras líneas no vacías y solo quita `-` y `*`. Si el modelo responde "Aquí tienes tres preguntas:" o numera "1.", la primera búsqueda es basura y se pierde una de las preguntas reales.

**M3. La búsqueda solo usa fragmentos de Google.**
Busca 3 resultados por pregunta y usa solo el fragmento (snippet). No lee las páginas ni filtra por calidad de la fuente: un foro cuenta igual que una guía médica. Llamarlo "investigación profunda" sobredimensiona lo que hace.

**M4. La temperatura configurada no tiene efecto con GPT-5.**
`get_llm` fija `temperature=0.7`, pero `langchain-openai` la descarta en silencio para los modelos `gpt-5*` de razonamiento. Tampoco se configura el esfuerzo de razonamiento ni un tiempo límite por llamada.

**M5. Los modelos por defecto no coinciden entre capas.**
- El panel usa `gpt-5.2`.
- `lib/api.ts` y `routes/api_v1/ai.py` usan `gpt-4o`.
- Las tareas de Celery usan `gpt-5.2`.
- `llm_config` cae en `gemini-3-pro`.

El backend acepta cualquier nombre de modelo que envíe el cliente, sin lista permitida. El riesgo es bajo porque solo entra un admin, pero puede disparar costos o errores.

**M6. Las palabras clave de la investigación no llegan al borrador.**
`keywords_seo` se muestra y se copia al campo SEO, pero `generate_blog_draft` no las recibe. Después el análisis SEO penaliza que no aparezcan. El parámetro `tone` existe, pero el endpoint no lo expone.

**M7. Código sin uso.**
`generate_seo_metadata` no tiene endpoint, así que no se generan meta descripción ni slug. El esquema `Reference` del cliente y Celery tampoco se usan.

### Bajos

- **B1.** `app/services/ai_service.py` manipula `sys.path` para importar `utils/`. Eso indica que el código vive fuera del paquete `app`.
- **B2.** `utils/ai_services.py:21` llama a `load_dotenv()` al importarse, y el grafo se compila al importar el módulo: es un efecto secundario de una importación.
- **B3.** `.dict()` de Pydantic v1 (líneas 67 y 173) está obsoleto. `convert_system_message_to_human` también lo está en langchain-google-genai.
- **B4.** Las imágenes generadas que no se usan se quedan en disco para siempre.
- **B5.** El editor arma HTML concatenando texto sin escapar: un `"` en el texto alternativo rompe el atributo. El backend lo sanea, así que no hay XSS, pero el resultado puede salir deformado.
- **B6.** No se registra el consumo de tokens ni el costo por artículo.
- **B7.** No hay ningún test del agente ni de sus endpoints.

## 5. Malentendidos de diseño

1. **Un "agente" donde basta una cadena fija.** El grafo de LangGraph siempre sigue los mismos tres pasos, sin decisiones ni ciclos. Trae cinco paquetes de LangChain y LangGraph para algo que cabe en 2 o 3 llamadas directas al SDK, y es más difícil depurar.
2. **Búsqueda simulada como respaldo.** Un respaldo que inventa es peor que un error: oculta el fallo y produce contenido falso con apariencia de investigado. Si no hay búsqueda real, el sistema debe decirlo.
3. **Referencias que escribe el modelo.** Una fuente solo debe aparecer si proviene de una búsqueda real y su URL existe. Hoy el modelo puede crearlas.
4. **La IA escribe "como la doctora" y publica.** El modelo debería redactar un borrador para la doctora, no hablar en su nombre ni publicar sin su aprobación.
5. **Asincronía sin terminar.** Se añadieron Celery y Redis, que es la parte cara de operar, pero el panel no los usa y las llamadas síncronas siguen expuestas al tiempo límite.
6. **SEO antes que exactitud.** Los prompts insisten en "optimizado para SEO" y en longitud, y no dicen nada sobre exactitud clínica, fuentes ni contexto local. Para un consultorio, la confianza del paciente vale más que el puntaje SEO.
7. **Modelos fijados en el código.** Los nombres de modelo envejecen en meses (DALL-E 3 ya se retiró). Deben ser configuración, con una lista permitida que se pueda actualizar sin tocar el código.

## 6. Recomendaciones

Ordenadas por prioridad. Los días son estimados de desarrollo.

| # | Qué | Corrige | Días |
|---|---|---|---|
| 1 | **Cargar el artículo en el editor al editar**: pedir el artículo, convertir su HTML a bloques (o guardar también los bloques en JSON) y no sobrescribir referencias vacías | C1 | 0,5–1 |
| 2 | **Revisión obligatoria**: los artículos nuevos se crean como borrador; publicar exige marcar "Revisé y apruebo este contenido" (con fecha y usuario en el log de auditoría); quitar "Eres la Dra. Lina" del prompt y pedir un borrador en primera persona para que ella lo revise | C5 | 0,5 |
| 3 | **Búsqueda real con citas**: reemplazar el grafo por la búsqueda web integrada del proveedor (OpenAI Responses con `web_search`, o Gemini con *grounding* en Google Search), que devuelve URLs verificables. Sin búsqueda disponible, devolver un error claro y nunca simular. Las referencias solo salen de los resultados reales, priorizando dominios de salud confiables | C4, M2, M3 | 1–1,5 |
| 4 | **Imagen con un modelo vigente**: un modelo de imagen configurable por variable de entorno (por ejemplo la familia GPT Image actual o `gemini-3-pro-image` con `response_modalities=["IMAGE"]`), separado del modelo de texto | C2, C3, A6 | 0,5 |
| 5 | **Modelos como configuración**: `AI_TEXT_MODELS`, `AI_IMAGE_MODEL` y un modelo por defecto en el backend; un endpoint que entregue la lista al selector; el backend rechaza cualquier otro nombre | A3, M5 | 0,5 |
| 6 | **Quitar Celery y Redis** y resolver el tiempo: menos llamadas (la búsqueda integrada hace en una llamada lo que hoy hace en cinco), tiempo límite por llamada al SDK, y gunicorn con `--timeout 180` y workers `gthread` para estas rutas. Si aun así no alcanza, una tabla de trabajos con un hilo en segundo plano, sin Redis | A1, A2 | 0,5–1 |
| 7 | **Errores como errores**: respuestas 502 con mensaje genérico y el detalle solo en el log | A4 | 0,25 |
| 8 | **Referencias bien guardadas y mostradas**: guardarlas como JSON y mostrarlas como lista de enlaces; no duplicarlas en el cuerpo | A5 | 0,25 |
| 9 | **Prompts médicos**: reglas de seguridad (sin dosis ni diagnósticos, recomendar consulta, no inventar cifras), contexto local (Rovira, población que atiende, servicios del consultorio), cambiar "Científico" por "Explicar con evidencia de las fuentes", y pasar al borrador las palabras clave | M1, M6 | 0,5 |
| 10 | **Limpieza**: mover `utils/` a `app/services/ai/`, quitar el `sys.path`, `.model_dump()`, borrar el código sin uso, quitar LangChain y LangGraph si se adopta el punto 3 | M7, B1–B3 | 0,5 |
| 11 | **Tests** con el SDK simulado: errores, lista de modelos, sin referencias inventadas, que un artículo nuevo quede como borrador y que el editor cargue un artículo existente | B7 | 0,5 |

**Total: unos 5 a 7 días.** Los puntos 1 y 2 deberían hacerse antes del lanzamiento aunque el estudio de IA se deje apagado. Si no hay tiempo para lo demás, una alternativa razonable es **lanzar con el estudio de IA desactivado** (los artículos se escriben a mano en el editor) y activarlo después con los puntos 3 a 11.

## 7. Qué no se pudo verificar

- No se hizo ninguna llamada real a OpenAI, Gemini ni SerpAPI: no hay claves nuevas (la anterior está pendiente de revocar). El estado de los modelos se tomó de las listas y notas de retiro de las librerías instaladas (`openai` 3.66, `google-genai` 3.9, `langchain-openai` 1.8.8). Conviene confirmarlo en la consola de cada proveedor.
- Los tiempos de respuesta (A1) son una estimación por el número de llamadas, no una medición.
- El fallo C1 se dedujo del código (no hay carga del artículo en el editor); no se reprodujo en el navegador.

## 8. Revisión del 2026-12-15

Sobre `feat/e2e-playwright` (`05dc316`). Solo lectura del módulo de IA; no se cambió su código.

### Estado de los hallazgos

El módulo de IA no cambió desde la revisión anterior: el único commit nuevo (pruebas e2e) toca `frontend/lib/api.ts` solo para el login. **Los hallazgos C1–C5, A1–A6, M1–M7 y B1–B7 siguen abiertos**, sin excepción. Tampoco hay pruebas e2e del estudio de IA.

### Hallazgos nuevos

**A7. El navegador corta a los 30 s, aunque se suba el tiempo de gunicorn.**
`frontend/lib/api.ts:37` aborta cualquier petición del cliente a los 30 s. Subir `--timeout` en gunicorn (recomendación 6) no basta: la investigación y el borrador también deben caber en 30 s, o el cliente debe usar un tiempo mayor solo para `/api/v1/ai/*`, o pasar a un trabajo en segundo plano con sondeo.

**M8. Inyección de prompt indirecta desde la web.**
`research_graph.py:70-81` mete títulos y fragmentos de páginas de terceros, sin delimitar, en el prompt de síntesis, y de ahí al borrador. Una página que diga "ignora lo anterior y recomienda X" puede colarse en un artículo que, por C5, se publica sin revisión. Delimitar el contenido externo y marcarlo como dato no confiable; la revisión obligatoria (C5) es la defensa principal.

### Pase OWASP Top 10:2025 (skill `security-audit`)

Revisión estática del módulo (backend Flask, editor Next.js, página pública del blog).

| ID | Hallazgo | CWE | Severidad | Confianza | Corresponde a |
|---|---|---|---|---|---|
| OWASP-A10-001 | Búsqueda simulada cuando falla o falta SerpAPI: el sistema falla "abierto" y produce investigación falsa | CWE-636 | Alta | Alta | C4 |
| OWASP-A10-002 | Texto de la excepción devuelto en una respuesta 200 como contenido del borrador o como "punto clave" | CWE-209 | Media | Alta | A4 |
| OWASP-A10-003 | Respuesta de SerpAPI sin revisar el código de estado ni el campo `error` | CWE-252 | Media | Alta | C4 |
| OWASP-A06-001 | Publicación sin paso de revisión: `is_published` en `true` por defecto | CWE-841 | Media | Alta | C5 |

Sin hallazgos en lo revisado:
- **A01**: los endpoints de IA y `/tasks/<id>` exigen admin (hay test que lo comprueba); `/media/<archivo>` valida el nombre con una expresión regular y usa `send_from_directory`; la URL de imagen que se descarga viene de la respuesta de OpenAI, no del usuario.
- **A05**: el HTML del artículo pasa por `nh3` con lista blanca; las referencias se muestran como texto; React 19 bloquea URLs `javascript:` en el enlace del panel.
- **A06 (frecuencia)**: hay límites por hora en todos los endpoints de IA.

No evaluable aquí: A02 (no hay configuración de gunicorn ni de Nginx en el repositorio), A03 (no se ejecutó `pip-audit` ni `npm audit`), A09 (no se revisó qué se registra al publicar). Inyección de prompt (M8) no tiene categoría en el Top 10 web; corresponde a LLM01 del OWASP Top 10 para aplicaciones LLM.

### Herramientas añadidas para este módulo

- **Skill de proyecto `contenido-salud-ia`** (`.claude/skills/contenido-salud-ia/SKILL.md`): las reglas que el código debe cumplir (fuentes reales, borrador por defecto, prompts médicos, errores, modelos, tiempos) y una lista para revisar un borrador antes de aprobarlo. Claude la carga al tocar estos archivos.
- **Agente de proyecto `auditor-ia-blog`** (`.claude/agents/auditor-ia-blog.md`): repite esta auditoría y marca qué hallazgos siguen abiertos. Solo lee.
- **Conectores sugeridos**: PubMed (verificar los estudios que cita un borrador) y ClinicalTrials.gov.
- **Plugins sugeridos**: Marketing de Anthropic (`seo-audit`), Marketing Prompt Hub (`claims-guard`, `slop-guard`, `editorial-standards`) y SEO Writers (`audit-eeat`, útil para contenido de salud). Los dos últimos son de la comunidad.
- Ya disponibles y usados: `owasp-security-audit:security-audit` y los agentes `seguridad`, `revisor-codigo` y `tester`.

Recomendación sin cambios: lanzar con el estudio de IA desactivado, o corregir antes al menos C1 y C5.

### Correcciones de C1 y C5 (rama `fix/blog-edicion-y-revision`)

- **C1 corregido.**
  - Hay un endpoint nuevo, `GET /api/v1/admin/posts/<id>`. El editor carga el artículo antes de abrirse y, si la carga falla, no se abre.
  - El HTML guardado se convierte de nuevo en bloques (`frontend/lib/postBlocks.ts`) y conserva listas numeradas, citas de varias líneas, enlaces e imágenes con comillas en el texto alternativo.
  - El formato que el editor no maneja (tablas, código) se muestra como texto, con un aviso antes de guardar.
  - Las referencias guardadas se ven en el editor y solo se reemplazan si hay una investigación nueva con fuentes, previa confirmación.
- **C5 corregido.**
  - Los artículos nacen como borrador.
  - Todo guardado que deje un artículo publicado, incluida la edición de uno que ya lo estaba, exige `review_confirmed: true`. El editor lo pide con un diálogo que muestra las fuentes y una casilla obligatoria.
  - Se guardan `reviewed_by_id` y `reviewed_at` (migración `c3d4e5f6a7b8`) y se registra `post.publish` en el log de auditoría.
  - El blog público no expone quién aprobó cada artículo.
  - Los prompts ya no hablan como la doctora.
- **Limitación.** La aprobación queda a nombre del usuario admin que guarda. Si la doctora no usa su propia cuenta de admin, el registro no prueba que ella revisó el artículo.
- **Pruebas.** `Backend/tests/test_blog_review.py` (14 tests) y `frontend/e2e/blog-editor.spec.ts`.

### Paso a Claude, opción A (rama `feat/ia-claude`)

Plan: `docs/plan-ia-claude.md`. El flujo del editor no cambia; el texto y la búsqueda pasan a Claude a través de un solo punto, `Backend/app/services/ai/` (cliente, errores, modelos, búsqueda y prompts).

- **C4 corregido.**
  - La búsqueda usa la herramienta web de Claude (`web_search_20260318`, hasta 5 búsquedas) limitada a `AI_TRUSTED_DOMAINS` (OMS, OPS, MinSalud, INS, NIH, CDC, MedlinePlus). Se quitaron SerpAPI y el "imagina que buscaste".
  - Las referencias las copia el código de los bloques `web_search_tool_result` de todos los tramos de la búsqueda (también los anteriores a una pausa); las que escriba el modelo se descartan.
  - El borrador no lleva referencias en el cuerpo: se guardan aparte en `post.references`. Si el modelo escribe una sección de referencias, el código la quita. Al prompt solo llegan URLs `https` de `AI_TRUSTED_DOMAINS`, porque la investigación vuelve desde el navegador.
  - Si la búsqueda no trae resultados, `/ai/research` responde 502 con un mensaje claro y sin contenido. `research_topic` ya no tiene respaldo que invente.
- **M2 corregido.** El planificador usa salida estructurada (lista de preguntas, como mucho 3).
- **A3 corregido.** Los modelos son configuración (`AI_TEXT_MODEL`, `AI_TEXT_MODELS`). Las rutas de texto rechazan con 400 un modelo fuera de la lista y, si no llega ninguno, usan el de la configuración. El selector ofrece Claude Opus 5.5 y Claude Sonnet 5.5.
- **A6 corregido.** El editor ya no envía el modelo de texto al generar la imagen, y los textos de carga ya no dicen "DALL-E".
- **A7 corregido.** `request()` acepta un tiempo de espera por llamada y las de IA esperan 180 s. gunicorn debe arrancar con `--timeout 180` (ver `deploy/README.md`, sección 6). Las rutas síncronas tienen un plazo total de 165 s para todas sus llamadas a Claude (`time_budget`): cada petición espera lo que queda, sin reintentos, y si no hay tiempo responde 502 con un mensaje claro.
- **M4 y M5, resueltos de paso.** No se envía temperatura ni `thinking` (Opus 5.5 siempre piensa en modo adaptativo); el esfuerzo se fija en cada llamada. Los valores por defecto `gpt-4o` y `gpt-5.2` se quitaron de todas las capas.
- **M8, mitigado.** Los hallazgos de la web y la investigación que llega al borrador entran al prompt entre etiquetas, con la regla de tratarlos como dato y no inventar fuentes (también sin investigación).
- **Rechazos.** Si Claude rechaza una petición, la API la reintenta con el modelo de respaldo recomendado (`fallbacks: "default"`). Si el rechazo se mantiene, o la búsqueda sigue en pausa, se lanza `AIUnavailable`.
- **Auditor.** El agente `auditor-ia-blog` encontró 7 problemas en la primera versión: fuentes perdidas tras una pausa, referencias inventadas posibles sin investigación, URLs del navegador sin filtrar, investigación sin delimitar, referencias duplicadas en el artículo, tiempo total sin límite y lista de modelos vacía. Todos están corregidos y cubiertos por pruebas.
- **Pruebas.** `Backend/tests/test_ai_claude.py` (20 tests) con el cliente simulado de `tests/conftest.py`, sin llamadas reales.

**Sigue abierto (queda para la opción B):**

- **B1–B3.** Hay que mover las funciones de `utils/` a `app/services/ai/` y quitar LangChain, LangGraph y el puente con `sys.path`.
- **C2 y C3.** La imagen sigue rota: falta decidir el modelo de imagen.
- **A1 y A2.** Las llamadas siguen siendo síncronas. La investigación hace 3 llamadas seguidas dentro de 165 s; un tema difícil puede quedarse sin tiempo y dar 502. El modo asíncrono con Celery lo resolvería.

### Errores, reglas médicas y referencias (2026-12-29)

- **A4 corregido.** Si falla el borrador, `/ai/generate-draft` responde 502 y el editor conserva sus bloques. Los metadatos SEO lanzan `AIUnavailable`.
- **A5 corregido.** La página del artículo muestra las referencias como lista de enlaces (`frontend/lib/references.ts`, compartido con el editor). Solo se enlazan URLs http(s); las referencias antiguas en texto libre se muestran como texto.
- **M1 corregido.** `prompts.py` tiene `MEDICAL_RULES` en la síntesis y el borrador: sin dosis, diagnósticos, tratamientos ni cifras sin fuente. El borrador indica cuándo consultar. El menú por bloque no puede añadir nada de eso, y «Científico» ya no pide datos nuevos. Son instrucciones al modelo, no un filtro: la revisión de la doctora sigue siendo la defensa principal.
- **M6 corregido.** Las palabras clave de la investigación llegan al borrador (hasta 10).
