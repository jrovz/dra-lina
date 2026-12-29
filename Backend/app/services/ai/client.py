"""Cliente de Claude: el único sitio del backend que llama a la API de Anthropic.

- Se crea una sola vez (credenciales: ANTHROPIC_API_KEY o `ant auth login`).
- Espera máxima de 150 s por petición; el SDK reintenta los errores pasajeros.
- Opus 5.5 piensa siempre en modo adaptativo: no se envía `thinking` y la
  profundidad se fija con `output_config.effort` en cada llamada.
- Si Claude rechaza la petición, la API la repite con el modelo de respaldo
  recomendado (`fallbacks: "default"`). Si aun así la rechaza, AIUnavailable.
- Las pausas de las herramientas del servidor (`pause_turn`) se continúan y el
  contenido de todos los tramos se junta en la respuesta final.
- `time_budget()` fija un plazo total para varias llamadas seguidas (la
  investigación hace 3), para no pasar del tiempo de gunicorn y del navegador.
"""
import contextvars
import logging
import threading
import time
from contextlib import contextmanager

import anthropic

from .errors import AIUnavailable
from .models import bot_model, resolve_model

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 150.0
MAX_RETRIES = 2
MAX_TOKENS = 16000
MAX_RESUMES = 5
FALLBACK_BETA = 'server-side-fallback-2026-07-01'

MIN_SECONDS_LEFT = 10.0

_client = None
_lock = threading.Lock()
_deadline = contextvars.ContextVar('ai_deadline', default=None)


@contextmanager
def time_budget(seconds: float):
    """Plazo total para las llamadas a Claude hechas dentro del bloque."""
    token = _deadline.set(time.monotonic() + seconds)
    try:
        yield
    finally:
        _deadline.reset(token)


def _messages_api():
    """API de mensajes con la espera ajustada al plazo que queda, si lo hay."""
    deadline = _deadline.get()
    if deadline is None:
        return get_client().beta.messages
    left = deadline - time.monotonic()
    if left < MIN_SECONDS_LEFT:
        logger.warning('Sin tiempo para otra llamada a Claude (quedan %.0f s)', left)
        raise AIUnavailable('La IA tardó demasiado. Inténtalo de nuevo.')
    # Con plazo no se reintenta: un reintento haría pasar del tiempo de gunicorn.
    return get_client().with_options(timeout=min(TIMEOUT_SECONDS, left), max_retries=0).beta.messages


def get_client():
    global _client
    if _client is None:
        with _lock:
            if _client is None:
                _client = anthropic.Anthropic(timeout=TIMEOUT_SECONDS, max_retries=MAX_RETRIES)
    return _client


def _request(method: str, *, model, messages, system, effort, max_tokens, tools, output_format, api=None):
    api = api or _messages_api
    params = {
        'model': model,
        'max_tokens': max_tokens,
        'messages': list(messages),
        'output_config': {'effort': effort},
        'betas': [FALLBACK_BETA],
        'fallbacks': 'default',
    }
    if system:
        params['system'] = system
    if tools:
        params['tools'] = tools
    if output_format is not None:
        params['output_format'] = output_format

    container_id = None
    content = []
    try:
        response = getattr(api(), method)(**params)
        content.extend(response.content)
        for _ in range(MAX_RESUMES):
            if response.stop_reason != 'pause_turn':
                break
            # Se devuelve la respuesta tal cual y el servidor sigue donde iba.
            params['messages'].append({'role': 'assistant', 'content': response.content})
            container = getattr(response, 'container', None)
            container_id = getattr(container, 'id', None) or container_id
            if container_id:
                params['container'] = container_id
            response = getattr(api(), method)(**params)
            content.extend(response.content)
    except anthropic.APIError:
        logger.exception('Fallo de la API de Claude (modelo %s)', params['model'])
        raise AIUnavailable()

    if response.stop_reason == 'refusal':
        details = getattr(response, 'stop_details', None)
        logger.warning('Claude rechazó la petición (categoría: %s)', getattr(details, 'category', None))
        raise AIUnavailable('La IA no pudo procesar este tema. Prueba con otra formulación.')
    if response.stop_reason == 'pause_turn':
        logger.warning('La búsqueda siguió en pausa tras %d continuaciones', MAX_RESUMES)
        raise AIUnavailable('La búsqueda tardó demasiado. Inténtalo de nuevo.')
    if response.stop_reason == 'max_tokens':
        logger.warning('Respuesta cortada por max_tokens (%d)', max_tokens)
        raise AIUnavailable('La respuesta de la IA quedó incompleta. Inténtalo de nuevo.')
    # Fuentes y texto de todos los tramos, no solo del último.
    response.content = content
    return response


def create(messages, *, model=None, system=None, effort='medium', max_tokens=MAX_TOKENS, tools=None):
    """Llamada normal. Devuelve la respuesta completa (ya sin pausas ni rechazos)."""
    return _request('create', model=resolve_model(model), messages=messages, system=system, effort=effort,
                    max_tokens=max_tokens, tools=tools, output_format=None)


def create_bot(messages, *, system, tools, timeout, max_tokens=4000, effort='medium'):
    """Llamada del bot de WhatsApp: modelo propio y espera corta, porque hay alguien esperando.

    Haiku no tiene modelo de respaldo en la API: un rechazo termina en AIUnavailable.
    Devuelve también las peticiones de herramientas (`stop_reason == 'tool_use'`).
    """
    def api():
        return get_client().with_options(timeout=timeout, max_retries=1).beta.messages

    return _request('create', model=bot_model(), messages=messages, system=system, effort=effort,
                    max_tokens=max_tokens, tools=tools, output_format=None, api=api)


def parse(messages, output_format, *, model=None, system=None, effort='medium', max_tokens=MAX_TOKENS):
    """Salida estructurada: devuelve la instancia validada de `output_format` (un modelo Pydantic)."""
    response = _request('parse', model=resolve_model(model), messages=messages, system=system, effort=effort,
                        max_tokens=max_tokens, tools=None, output_format=output_format)
    parsed = getattr(response, 'parsed_output', None)
    if parsed is None:
        logger.error('Claude no devolvió una salida estructurada válida')
        raise AIUnavailable()
    return parsed


def text_of(response) -> str:
    """Une los bloques de texto de una respuesta."""
    return ''.join(b.text for b in response.content if getattr(b, 'type', None) == 'text').strip()
