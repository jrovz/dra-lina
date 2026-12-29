"""Lo que el bot guarda en Redis: conversaciones, mensajes ya recibidos y contadores del día.

Todo caduca solo. Las claves llevan una huella (HMAC) de la persona o del mensaje, no el
teléfono: los ids de mensaje de Meta también lo contienen, codificado.
"""
import hashlib
import hmac
import json
import threading

import redis
from flask import current_app

from app.services.booking import clinic_now

HISTORY_SECONDS = 24 * 3600        # se cuenta desde el último mensaje
SEEN_SECONDS = 8 * 24 * 3600       # Meta reintenta durante 7 días
COUNTER_SECONDS = 2 * 24 * 3600
MAX_TURNS = 10                     # preguntas anteriores que se envían a Claude

_client = None
_lock = threading.Lock()


def get_redis():
    global _client
    if _client is None:
        with _lock:
            if _client is None:
                _client = redis.Redis.from_url(
                    current_app.config['CELERY_BROKER_URL'], decode_responses=True,
                    socket_timeout=5, socket_connect_timeout=2,
                )
    return _client


def fingerprint(value: str) -> str:
    key = current_app.config['SECRET_KEY'].encode()
    return hmac.new(key, f'whatsapp:{value}'.encode(), hashlib.sha256).hexdigest()[:32]


# --- Mensajes repetidos ---

def mark_seen(message_id: str) -> bool:
    """Apunta el mensaje. False si ya se había recibido."""
    return bool(get_redis().set(f'wa:seen:{fingerprint(message_id)}', '1', nx=True, ex=SEEN_SECONDS))


def forget_seen(message_id: str):
    get_redis().delete(f'wa:seen:{fingerprint(message_id)}')


# --- Historial ---

def load(user: str) -> list | None:
    """Turnos anteriores (cada uno, una lista de mensajes para Claude). None si no hay conversación."""
    raw = get_redis().get(f'wa:chat:{user}')
    return json.loads(raw) if raw else None


def save(user: str, turns: list):
    get_redis().set(f'wa:chat:{user}', json.dumps(turns[-MAX_TURNS:], ensure_ascii=False), ex=HISTORY_SECONDS)


# --- Límites diarios ---

ALLOWED, NOTICE, SILENT = 'permitido', 'avisar', 'callar'


def count_message(user: str) -> str:
    """Cuenta el mensaje. Al pasar un límite, se avisa una sola vez al día y luego se calla."""
    store = get_redis()
    day = clinic_now().date().isoformat()

    def over(key, limit):
        total = store.incr(key)
        store.expire(key, COUNTER_SECONDS)
        return total > limit

    config = current_app.config
    if not over(f'wa:count:{day}:{user}', config['WHATSAPP_DAILY_PER_USER']) \
            and not over(f'wa:count:{day}:total', config['WHATSAPP_DAILY_TOTAL']):
        return ALLOWED
    first = store.set(f'wa:limit:{day}:{user}', '1', nx=True, ex=COUNTER_SECONDS)
    return NOTICE if first else SILENT
