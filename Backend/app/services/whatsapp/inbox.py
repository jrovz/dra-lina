"""Entrada de mensajes: firma de Meta, lectura del aviso y paso a la cola."""
import hashlib
import hmac
import logging

from celery import Celery
from flask import current_app

from . import conversation

logger = logging.getLogger(__name__)

TASK_NAME = 'whatsapp.reply'
QUEUE = 'whatsapp'
# Pasado este tiempo no se responde: la pregunta ya no viene al caso y Meta solo
# admite respuestas libres durante 24 horas.
MAX_AGE_SECONDS = 12 * 3600
# Cosas que no esperan respuesta (reacciones, avisos del sistema...)
IGNORED_TYPES = {'reaction', 'system', 'unsupported', 'unknown'}


def valid_signature(body: bytes, header: str | None) -> bool:
    secret = current_app.config['WHATSAPP_APP_SECRET']
    if not secret or not header:
        return False
    expected = 'sha256=' + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.encode(), header.encode())


def read_messages(payload) -> list[dict]:
    """Mensajes dirigidos a nuestro número, reducidos a lo que el bot necesita."""
    messages = []
    for value in _values(payload):
        for status in _dicts(value.get('statuses')):
            if status.get('status') == 'failed':
                # Meta avisa aquí, después de aceptar el envío (por ejemplo, si falta el medio de pago)
                codes = [error.get('code') for error in _dicts(status.get('errors'))]
                logger.error('Meta no entregó un mensaje del bot (códigos: %s)', codes)
        for message in _dicts(value.get('messages')):
            parsed = _parse(message)
            if parsed:
                messages.append(parsed)
    return messages


def _dicts(items):
    return [item for item in items if isinstance(item, dict)] if isinstance(items, list) else []


def _values(payload):
    entries = _dicts(payload.get('entry')) if isinstance(payload, dict) else []
    for entry in entries:
        for change in _dicts(entry.get('changes')):
            value = change.get('value')
            if change.get('field') != 'messages' or not isinstance(value, dict):
                continue
            metadata = value.get('metadata')
            number = metadata.get('phone_number_id') if isinstance(metadata, dict) else None
            if number == current_app.config['WHATSAPP_PHONE_NUMBER_ID']:
                yield value


def _parse(message):
    kind = message.get('type')
    phone, user_id = message.get('from'), message.get('from_user_id')
    # Quien usa nombre de usuario puede no mostrar su teléfono: Meta solo manda su id.
    if not message.get('id') or not (phone or user_id) or not kind or kind in IGNORED_TYPES:
        return None
    content = message.get(kind)
    content = content if isinstance(content, dict) else {}
    try:
        sent_at = int(message.get('timestamp') or 0)
    except (TypeError, ValueError):
        sent_at = 0
    return {
        'id': str(message['id']),
        'user': str(user_id or phone),
        'recipient': {'to': str(phone)} if phone else {'recipient': str(user_id)},
        'type': kind,
        # El texto que acompaña a una foto también se revisa por si es una urgencia
        'text': str(content.get('body') or content.get('caption') or ''),
        'sent_at': sent_at,
    }


def enqueue(message: dict):
    """Pasa el mensaje al proceso en segundo plano (dra-lina-worker)."""
    # Un cliente ligero: importar celery_app crearía otra aplicación Flask dentro de la API.
    queue = Celery(broker=current_app.config['CELERY_BROKER_URL'], set_as_current=False)
    queue.conf.broker_transport_options = {'socket_timeout': 5, 'socket_connect_timeout': 2}
    with queue:
        queue.send_task(TASK_NAME, args=[message], queue=QUEUE, expires=MAX_AGE_SECONDS,
                        ignore_result=True, retry=False)


def receive(payload):
    """Encola los mensajes nuevos. Si algo falla, el error sube y Meta lo reintenta."""
    for message in read_messages(payload):
        if not conversation.mark_seen(message['id']):
            continue
        try:
            enqueue(message)
        except Exception:
            conversation.forget_seen(message['id'])
            raise
