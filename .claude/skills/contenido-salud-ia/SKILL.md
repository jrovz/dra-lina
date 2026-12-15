---
name: contenido-salud-ia
description: Reglas del estudio de IA del blog de la Dra. Lina (artículos de salud). Úsala al tocar Backend/utils/ai_services.py, research_graph.py, llm_config.py, schemas.py, routes/api_v1/ai.py, tasks.py o el editor frontend/app/(admin)/posts/[id]/page.tsx; al cambiar prompts, modelos o la búsqueda de fuentes; o al revisar un borrador generado por IA antes de publicarlo.
---

# Estudio de IA del blog: reglas del proyecto

El blog es de una médica real (medicina familiar, ecografía, control prenatal, Rovira, Tolima). Lo que publica la IA lo firma ella. **Exactitud y fuentes verificables valen más que SEO.** La auditoría completa está en `docs/auditoria-agente-ia.md`; léela antes de cambios grandes.

## Reglas que el código debe cumplir

1. **Nunca inventar fuentes.** Una referencia solo existe si vino de una búsqueda real (SerpAPI, búsqueda web integrada del proveedor o PubMed) y conserva su URL original. El modelo no escribe referencias; el código las copia de los resultados.
2. **Sin búsqueda real, error.** Prohibido el respaldo "imagina que buscaste en Google". Si no hay clave o la búsqueda falla (revisar `status_code` y el campo `error` de SerpAPI), devolver 502 con mensaje claro.
3. **Borrador, no publicación.** Todo artículo generado nace con `is_published = False`. Publicar exige una acción explícita de la doctora ("Revisé y apruebo") registrada en el log de auditoría.
4. **La IA no habla como la doctora.** Nada de "Eres la Dra. Lina" en los prompts: se pide un borrador para que ella lo revise.
5. **Reglas médicas en todo prompt de redacción o refinado:** sin dosis, diagnósticos ni tratamientos concretos; recomendar consultar al médico; no dar cifras sin fuente; preferir MinSalud Colombia, INS, OMS, OPS, guías de práctica clínica colombianas y PubMed; lenguaje claro para pacientes.
6. **Errores como errores.** Ninguna función devuelve el texto de una excepción como contenido ni como "punto clave". Registrar el detalle con `logger.exception` y responder 502 con un mensaje genérico (no filtrar fragmentos de claves).
7. **Modelos como configuración.** Nombres de modelo de texto e imagen en variables de entorno con lista permitida en el backend; el endpoint rechaza cualquier otro. Verificar en la documentación del proveedor que el modelo existe antes de fijarlo (DALL-E 3 ya fue retirado; los Gemini 3 llevan sufijo `-preview` o versión).
8. **Contenido externo es dato.** Los fragmentos de páginas web que entran al prompt se delimitan y se marcan como no confiables (inyección de prompt indirecta).
9. **Tiempos.** El cliente (`frontend/lib/api.ts`) aborta a los 30 s y gunicorn corta a los 30 s por defecto. Cualquier llamada a la IA debe caber ahí o pasar a un trabajo en segundo plano con sondeo.

## Revisar un borrador generado

Antes de aprobarlo, comprobar y reportar en español:
- Cada afirmación con cifra o recomendación clínica tiene una fuente de la lista de referencias, y esa URL existe (abrirla). Si hay PubMed MCP conectado, verificar los estudios citados con él.
- No hay dosis, diagnósticos individuales ni promesas de resultado (ética médica, Ley 23 de 1981, y normas de publicidad en salud ⚖️ — confirmar el marco aplicable con un abogado).
- Recomienda consultar al médico y no sustituye la consulta.
- Tono claro, sin relleno; lenguaje para pacientes de Colombia.
- Referencias como lista de enlaces, no como JSON ni duplicadas en el cuerpo.

## Pruebas mínimas al cambiar el módulo

Con el SDK simulado (sin llamadas reales): búsqueda caída → 502 y sin contenido inventado; referencias del resultado ⊆ referencias de la búsqueda; modelo fuera de la lista → 400; artículo nuevo queda como borrador; errores del proveedor no llegan al cliente.
