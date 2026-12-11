# Auditoría de accesibilidad — Dra. Lina

**Estándar:** WCAG 2.1 AA · **Fecha:** 2026-12-10
**Método:** build de producción (`next build` + `next start`) con datos de `seed_data.py`. Contraste calculado en el navegador sobre los colores renderizados (convertidos desde `oklch`), inventario de etiquetas, nombres accesibles y encabezados, navegación con teclado, vista móvil a 375 px y revisión del código.
**Páginas:** `/`, `/reservar` (los 5 pasos), `/blog`, `/blog/[slug]`, `/doctores`, `/terminos`, `/login`, `/dashboard`, `/appointments`, `/doctors`, `/services`, `/posts`, `/posts/new`.

## Resumen

**Problemas:** 17 · **Críticos:** 4 · **Graves:** 8 · **Menores:** 5

Lo más importante: **los formularios no tienen etiquetas asociadas** (la reserva, el login y el editor), el **asistente de reserva no anuncia nada** a los lectores de pantalla (cambios de paso, franjas seleccionadas, errores) y la web **no respeta "reducir movimiento"** pese a usar animaciones en todas las secciones. El contraste del texto principal es correcto; fallan los textos secundarios en gris claro.

No cubierto: prueba con lector de pantalla real (NVDA/VoiceOver) y zoom al 200 % en todas las páginas. Ambas quedan para la verificación final.

## Hallazgos

### Perceptible

| # | Problema | Criterio | Severidad | Recomendación |
|---|---|---|---|---|
| P1 | Las etiquetas de los campos de la reserva (paso 3 fecha, paso 4 datos), el login y el editor de posts son `<label>` sin `htmlFor` ni campo anidado: el lector de pantalla anuncia "campo de edición" sin nombre. El editor usa solo `placeholder`. | 1.3.1 / 3.3.2 / 4.1.2 | 🔴 Crítico | `<label htmlFor>` + `id` en cada campo; los `placeholder` no sustituyen la etiqueta |
| P2 | Pasos pendientes del asistente (número y texto) en gris sobre blanco: 2.4:1 y 2.6:1 | 1.4.3 | 🟡 Grave | Subir a `slate-600` o equivalente (≥ 4.5:1) |
| P3 | Fechas de los artículos (`/blog`, `/blog/[slug]`): `slate-400` sobre blanco, 2.6:1 | 1.4.3 | 🟡 Grave | Mismo ajuste |
| P4 | Copyright del pie: 3.7:1; "Panel Admin" en la barra móvil del panel: 3.7:1; botón "Eliminar" en tablas admin: 3.8:1 | 1.4.3 | 🟡 Grave | ≥ 4.5:1 |
| P5 | Editor: asa de arrastre `⋮⋮` 1.5:1 y "+ Añadir bloque" 2.5:1 | 1.4.3 / 1.4.11 | 🟢 Menor | Oscurecer o dar nombre accesible |
| P6 | Jerarquía de encabezados con saltos: en `/blog` se pasa de `h1` a `h3`; el pie usa `h3`/`h4` como rótulos en todas las páginas | 1.3.1 | 🟢 Menor | `h2` para tarjetas del blog; rótulos del pie como `<p>` o `h2` visualmente pequeños |
| P7 | Las tarjetas de médico del paso 1 tienen borde negro (`border-2` sin color, que en Tailwind 4 es `currentColor`): no es un problema de contraste, pero sí de coherencia visual | — | 🟢 Menor | Color de borde explícito |

### Operable

| # | Problema | Criterio | Severidad | Recomendación |
|---|---|---|---|---|
| O1 | Las animaciones de entrada (`AnimatedSection`, `BackgroundOrbs`, `fadeIn` de `main`) se ejecutan aunque el sistema pida reducir el movimiento | 2.3.3 (AAA) / buena práctica AA | 🔴 Crítico para usuarios con trastornos vestibulares | `useReducedMotion` de framer-motion y `@media (prefers-reduced-motion)` en CSS |
| O2 | Botones de icono sin nombre accesible: abrir y cerrar menú del panel (2 botones en la barra móvil y la barra lateral) | 4.1.2 / 2.4.4 | 🔴 Crítico | `aria-label="Abrir menú"` / `"Cerrar menú"` + `aria-expanded` |
| O3 | El menú móvil público no indica su estado (`aria-expanded`, `aria-controls`) y su nombre es "Menu" en inglés | 4.1.2 | 🟡 Grave | `aria-expanded`, `aria-controls`, `aria-label="Menú"` |
| O4 | No hay enlace "Saltar al contenido" y el `header` es `fixed`: con teclado hay que recorrer la navegación en cada página | 2.4.1 | 🟡 Grave | Enlace oculto hasta recibir foco que lleve a `#contenido` |
| O5 | El foco visible depende del anillo por defecto del navegador; en 23 sitios se quita con `outline-none` y se sustituye por un anillo de 20 % de opacidad poco visible | 2.4.7 | 🟡 Grave | Estilo `:focus-visible` global de alto contraste |
| O6 | Al cambiar de paso en la reserva el foco se queda en el botón que ya no existe; el usuario de teclado vuelve al inicio de la página | 2.4.3 | 🟡 Grave | Mover el foco al encabezado del paso nuevo (`tabIndex={-1}`) |
| O7 | Enlaces de texto del menú y pie con área de 18 px de alto | 2.5.5 (AAA) / 2.5.8 (2.2 AA: 24 px) | 🟢 Menor | `py` para llegar a ≥ 24 px (44 px en móvil) |

### Comprensible

| # | Problema | Criterio | Severidad | Recomendación |
|---|---|---|---|---|
| C1 | Los errores de la reserva muestran el texto técnico de la API (`API Error 409: {"error": ...}`) y no se anuncian | 3.3.1 / 4.1.3 | 🔴 Crítico | Mostrar solo el mensaje del servidor, en `role="alert"` |
| C2 | Los campos obligatorios no se marcan como tales visualmente ni con `aria-required`; el botón "Revisar" se desactiva sin explicar qué falta | 3.3.2 / 3.3.1 | 🟡 Grave | Indicar obligatorios, validar al salir del campo y explicar el error junto al campo |
| C3 | Faltan `autocomplete` (`name`, `tel`, `email`) e `inputmode` en el formulario de datos; el documento no explica el formato esperado | 1.3.5 | 🟢 Menor (AA en 1.3.5) | Añadir `autoComplete` y ayudas de formato |

### Robusto

| # | Problema | Criterio | Severidad | Recomendación |
|---|---|---|---|---|
| R1 | Las franjas horarias y las tarjetas seleccionables no exponen su estado (`aria-pressed` / radio) | 4.1.2 | 🟡 Grave | Usar un grupo de radio (`role="radiogroup"`) o `aria-pressed` |
| R2 | El indicador de pasos no comunica el paso actual (`aria-current="step"`) | 4.1.2 / 1.3.1 | (incluido en O6) | Lista ordenada con `aria-current` |

## Contraste medido

| Elemento | Primer plano | Fondo | Ratio | Requerido | ¿Pasa? |
|---|---|---|---|---|---|
| Texto de párrafo (`slate-600`) | `#475569` | blanco | 7.6:1 | 4.5:1 | ✅ |
| Botón principal (blanco sobre degradado índigo→violeta) | blanco | `#4f46e5`→`#7c3aed` | 6.3–5.7:1 | 4.5:1 | ✅ |
| Paso pendiente del asistente | `slate-400` | blanco | 2.4–2.6:1 | 4.5:1 | ❌ |
| Fecha de artículo | `slate-400` | blanco | 2.6:1 | 4.5:1 | ❌ |
| Copyright del pie | `slate-500` | `slate-900` | 3.7:1 | 4.5:1 | ❌ |
| "Eliminar" en tablas admin | `red-400` | blanco | 3.8:1 | 4.5:1 | ❌ |
| "+ Añadir bloque" | `slate-400` | blanco | 2.5:1 | 4.5:1 | ❌ |

## Teclado

| Elemento | Orden | Enter/Espacio | Escape | Observación |
|---|---|---|---|---|
| Menú público | Correcto | Abre y cierra | No cierra | Falta `Escape` y estado |
| Asistente de reserva | Correcto dentro del paso | Funciona | — | El foco se pierde al cambiar de paso (O6) |
| Barra lateral admin (móvil) | — | Abre | No cierra | Botones sin nombre (O2), sin `Escape` ni trampa de foco |

## Otros fallos encontrados durante la auditoría

- **Al recargar cualquier página del panel se redirige al login** aunque la sesión siga activa: `app/(admin)/layout.tsx` comprueba `isAuthenticated` en el mismo render en que `hydrate()` todavía no ha leído `localStorage`. Es un fallo funcional (y bloquearía las pruebas e2e), no de accesibilidad.
- La pantalla de horarios del médico no existe todavía (la API se añadió en la fase 2).

## Prioridades

1. **Etiquetas de formularios y errores anunciados** (P1, C1): bloquean reservar con lector de pantalla.
2. **Botones de icono con nombre y estado** (O2, O3) y **foco visible** (O5).
3. **Reducir movimiento** (O1).
4. **Asistente de reserva**: foco al cambiar de paso, estado de selección y pasos (O6, R1, R2).
5. Contrastes de texto secundario (P2–P5), salto al contenido (O4), encabezados y `autocomplete` (P6, C3, O7).

La mayoría se resuelve en los componentes que el rediseño de la fase 3 va a reescribir, así que se corrigen ahí mismo.

## Estado de corrección (fase 3)

Todos los hallazgos se corrigieron en el rediseño. Verificación sobre la compilación de producción servida en local:

| Hallazgo | Corrección | Verificado |
|---|---|---|
| P1, C2, C3 | Todos los campos tienen `<label for>`; los obligatorios se indican en el texto; errores por campo con `aria-invalid` y `aria-describedby`; el foco va al primer campo con error; `autocomplete` en nombre, teléfono, correo y login | Script: 0 controles sin nombre accesible en público y panel |
| P2–P5 | Texto secundario a `slate-600` o más oscuro; pie en `slate-300/400` sobre `slate-900`; "Eliminar" en `red-700` | Script de contraste: 0 fallos en `/`, `/reservar`, `/blog/*`, `/login`, `/doctors`, `/appointments`, `/posts/new` |
| P6 | Jerarquía h1 → h2 → h3 en todas las páginas; tarjetas con nivel de título configurable | Revisión del árbol de títulos |
| P7 | Todos los bordes con color explícito | Capturas |
| O1 | Sin animaciones de entrada; el único movimiento automático (barrido del abanico) se desactiva con `prefers-reduced-motion` | CSS |
| O2 | Botones de icono con `aria-label`; emojis decorativos con `aria-hidden` | Script |
| O3 | Menú móvil con `aria-expanded`, `aria-controls`, nombre "Abrir/Cerrar menú" y cierre con Escape | Probado con teclado |
| O4 | Enlace "Saltar al contenido" a `main#contenido` | — |
| O5 | `:focus-visible` global de 3 px en indigo-600 (blanco sobre fondo oscuro) | — |
| O6 | Al cambiar de paso del asistente, el foco va al título del paso | Probado: foco en "Revisa y confirma" |
| O7 | Objetivos táctiles de al menos 44 px | — |
| C1 | El error del servidor se muestra limpio en `role="alert"` (p. ej. "El horario seleccionado no está disponible") | Probado contra la API |
| R1, R2 | Servicio, médico y hora son grupos de radio nativos; el paso actual lleva `aria-current="step"` | — |
| Recarga del panel | El layout espera a leer la sesión guardada antes de redirigir | Probado: entrar a `/dashboard` con sesión no expulsa al login |

Pendiente: probar con lector de pantalla real (NVDA u Orca) y zoom al 200 %.
