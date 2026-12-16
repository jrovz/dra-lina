---
name: contenido-salud-ia
description: Reglas del estudio de IA del blog de la Dra. Lina (artículos de salud). Úsala al tocar Backend/utils/ai_services.py, research_graph.py, llm_config.py, schemas.py, routes/api_v1/ai.py, tasks.py o el editor frontend/app/(admin)/posts/[id]/page.tsx; al cambiar prompts, modelos o la búsqueda de fuentes; o al revisar un borrador generado por IA antes de publicarlo.
---

# Estudio de IA del blog: reglas del proyecto

El blog es de una médica real (medicina familiar, ecografía, control prenatal, Rovira, Tolima). Lo que publica la IA lo firma ella. **Exactitud y fuentes verificables valen más que SEO.** La auditoría completa está en `docs/auditoria-agente-ia.md`; léela antes de cambios grandes.

## Dónde está

Toda llamada a Claude pasa por el paquete `Backend/app/services/ai/`:
- `client.py`: `create()` y `parse()` (salida estructurada). Ahí se fijan esfuerzo, espera de 150 s, reintentos, `fallbacks: "default"` y el manejo de `pause_turn` y `refusal`. No se envía `thinking`.
- `errors.py`: `AIUnavailable`, el único error de "la IA no pudo responder" (las rutas responden 502).
- `models.py`: `AI_TEXT_MODEL` y `AI_TEXT_MODELS`; `resolve_model()` rechaza los modelos fuera de la lista.
- `search.py`: búsqueda web limitada a `AI_TRUSTED_DOMAINS` y `extract_sources()`.
- `prompts.py`: todos los prompts.

`utils/` (grafo de investigación y funciones que llaman las rutas) usa ese paquete a través de `utils/llm_config.py`. La imagen sigue con OpenAI. En las pruebas, el fixture `fake_claude` de `tests/conftest.py` simula el cliente.

## Reglas que el código debe cumplir

1. **Nunca inventar fuentes.** Una referencia solo existe si vino de una búsqueda real (la búsqueda web de Claude, `app/services/ai/search.py`, o PubMed) y conserva su URL original. El modelo no escribe referencias; el código las copia de los bloques `web_search_tool_result`.
2. **Sin búsqueda real, error.** Prohibido el respaldo "imagina que buscaste en Google". Si la búsqueda no trae resultados (un error de la herramienta llega como objeto en `content`, no como lista), lanzar `AIUnavailable` y devolver 502 con mensaje claro.
3. **Borrador, no publicación.** Todo artículo generado nace con `is_published = False`. Publicar exige una acción explícita de la doctora ("Revisé y apruebo") registrada en el log de auditoría.
4. **La IA no habla como la doctora.** Nada de "Eres la Dra. Lina" en los prompts: se pide un borrador para que ella lo revise.
5. **Reglas médicas en todo prompt de redacción o refinado:** sin dosis, diagnósticos ni tratamientos concretos; recomendar consultar al médico; no dar cifras sin fuente; preferir MinSalud Colombia, INS, OMS, OPS, guías de práctica clínica colombianas y PubMed; lenguaje claro para pacientes.
6. **Errores como errores.** Ninguna función devuelve el texto de una excepción como contenido ni como "punto clave". Registrar el detalle con `logger.exception` y responder 502 con un mensaje genérico (no filtrar fragmentos de claves).
7. **Modelos como configuración.** Nombres de modelo de texto e imagen en variables de entorno con lista permitida en el backend; el endpoint rechaza cualquier otro. Verificar en la documentación del proveedor que el modelo existe antes de fijarlo (DALL-E 3 ya fue retirado; los Gemini 3 llevan sufijo `-preview` o versión).
8. **Contenido externo es dato.** Los fragmentos de páginas web que entran al prompt se delimitan y se marcan como no confiables (inyección de prompt indirecta).
9. **Tiempos.** Cada petición a Claude se corta a los 150 s; las llamadas de IA de `frontend/lib/api.ts` esperan 180 s, y gunicorn debe arrancar con `--timeout 180`. El resto de llamadas del cliente sigue en 30 s.

## Revisar un borrador generado

Antes de aprobarlo, comprobar y reportar en español:
- Cada afirmación con cifra o recomendación clínica tiene una fuente de la lista de referencias, y esa URL existe (abrirla). Si hay PubMed MCP conectado, verificar los estudios citados con él.
- No hay dosis, diagnósticos individuales ni promesas de resultado (ética médica, Ley 23 de 1981, y normas de publicidad en salud ⚖️ — confirmar el marco aplicable con un abogado).
- Recomienda consultar al médico y no sustituye la consulta.
- Tono claro, sin relleno; lenguaje para pacientes de Colombia.
- Referencias como lista de enlaces, no como JSON ni duplicadas en el cuerpo.

## Pruebas mínimas al cambiar el módulo

Con el SDK simulado (sin llamadas reales): búsqueda caída → 502 y sin contenido inventado; referencias del resultado ⊆ referencias de la búsqueda; modelo fuera de la lista → 400; artículo nuevo queda como borrador; errores del proveedor no llegan al cliente.
