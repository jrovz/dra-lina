"""Búsqueda web con la herramienta de Claude, limitada a dominios de salud confiables.

Las referencias salen SOLO de los resultados reales (`web_search_tool_result`):
el modelo nunca escribe una URL que acabe en la lista de fuentes.
"""
import logging
import os

from . import client
from .errors import AIUnavailable
from .prompts import SEARCH_SYSTEM, search_prompt

logger = logging.getLogger(__name__)

DEFAULT_TRUSTED_DOMAINS = 'who.int,paho.org,minsalud.gov.co,ins.gov.co,nih.gov,cdc.gov,medlineplus.gov'
MAX_SEARCHES = 5
MAX_SOURCES = 10


def trusted_domains() -> list[str]:
    domains = [d.strip() for d in (os.getenv('AI_TRUSTED_DOMAINS') or '').split(',') if d.strip()]
    return domains or DEFAULT_TRUSTED_DOMAINS.split(',')


def is_trusted_url(url: str) -> bool:
    """https y en uno de los dominios confiables (o un subdominio)."""
    from urllib.parse import urlparse
    parsed = urlparse(url or '')
    host = (parsed.hostname or '').lower()
    return parsed.scheme == 'https' and any(host == d or host.endswith('.' + d) for d in trusted_domains())


def web_search_tool() -> dict:
    return {
        'type': 'web_search_20260318',
        'name': 'web_search',
        'max_uses': MAX_SEARCHES,
        'allowed_domains': trusted_domains(),
        'user_location': {'type': 'approximate', 'country': 'CO', 'timezone': 'America/Bogota'},
    }


def extract_sources(content, limit: int = MAX_SOURCES) -> list[dict]:
    """Saca título y URL de los bloques web_search_tool_result (sin duplicados).

    El fragmento (`snippet`) se toma del primer texto que Claude citó de esa URL.
    Un error de búsqueda llega como un objeto en `content` (no una lista) y se omite.
    """
    sources, seen = [], set()
    for block in content:
        if getattr(block, 'type', None) != 'web_search_tool_result':
            continue
        results = getattr(block, 'content', None)
        if not isinstance(results, list):
            logger.warning('Error de la búsqueda web: %s', getattr(results, 'error_code', results))
            continue
        for r in results:
            url = getattr(r, 'url', '') or ''
            if getattr(r, 'type', None) != 'web_search_result' or not url or url in seen:
                continue
            seen.add(url)
            sources.append({'title': getattr(r, 'title', '') or url, 'url': url, 'snippet': ''})

    by_url = {s['url']: s for s in sources}
    for block in content:
        for c in getattr(block, 'citations', None) or []:
            src = by_url.get(getattr(c, 'url', None))
            if src is not None and not src['snippet']:
                src['snippet'] = (getattr(c, 'cited_text', '') or '')[:300]
    return sources[:limit]


def search(topic: str, queries: list[str], model: str | None = None) -> tuple[str, list[dict]]:
    """Busca las preguntas en una sola llamada. Devuelve (resumen de lo hallado, fuentes).

    Lanza AIUnavailable si la búsqueda no trae ningún resultado.
    """
    response = client.create(
        [{'role': 'user', 'content': search_prompt(topic, queries)}],
        model=model, system=SEARCH_SYSTEM, effort='medium', tools=[web_search_tool()],
    )
    sources = extract_sources(response.content)
    if not sources:
        logger.warning('La búsqueda web no devolvió resultados para: %s', topic)
        raise AIUnavailable('No se encontraron fuentes confiables para este tema. Prueba con otra formulación.')
    return client.text_of(response), sources
