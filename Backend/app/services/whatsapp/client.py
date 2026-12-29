"""Cliente de la API de WhatsApp (Cloud API de Meta): el único sitio que la llama.

Los errores se registran con el código de Meta, nunca con el texto ni el destinatario.
"""
import logging
import time

import requests
from flask import current_app

logger = logging.getLogger(__name__)

GRAPH_URL = 'https://graph.facebook.com'
TIMEOUT_SECONDS = 10
RETRY_WAIT_SECONDS = 1
MAX_TEXT = 4096
MAX_BUTTON_BODY = 1024


class WhatsAppError(Exception):
    """Meta no aceptó el mensaje."""


def send_text(recipient: dict, body: str):
    # Sin vista previa: Meta tendría que abrir el enlace y ocuparía media pantalla.
    _send(recipient, {'type': 'text', 'text': {'body': body[:MAX_TEXT], 'preview_url': False}})


def send_link(recipient: dict, body: str, button: str, url: str):
    """Mensaje con un botón que abre una dirección web."""
    _send(recipient, {'type': 'interactive', 'interactive': {
        'type': 'cta_url',
        'body': {'text': body[:MAX_BUTTON_BODY]},
        'action': {'name': 'cta_url', 'parameters': {'display_text': button, 'url': url}},
    }})


def _send(recipient: dict, content: dict):
    """`recipient`: {'to': teléfono} o {'recipient': id de usuario}, para quien oculta su teléfono."""
    config = current_app.config
    url = f"{GRAPH_URL}/{config['WHATSAPP_API_VERSION']}/{config['WHATSAPP_PHONE_NUMBER_ID']}/messages"
    payload = {'messaging_product': 'whatsapp', 'recipient_type': 'individual', **recipient, **content}
    headers = {'Authorization': f"Bearer {config['WHATSAPP_TOKEN']}"}
    for last_try in (False, True):
        try:
            response = requests.post(url, json=payload, headers=headers, timeout=TIMEOUT_SECONDS)
        except requests.ConnectionError as exc:
            # Casi siempre es que no llegó a Meta: repetir no duplica el mensaje.
            error, retry = type(exc).__name__, True
        except requests.RequestException as exc:
            # Quizá sí llegó (la espera se agotó leyendo la respuesta): no se repite.
            error, retry = type(exc).__name__, False
        else:
            if response.ok:
                return
            error = f'HTTP {response.status_code}, código {_error_code(response)}'
            retry = response.status_code == 429 or response.status_code >= 500
        if last_try or not retry:
            logger.error('WhatsApp no aceptó un mensaje: %s', error)
            raise WhatsAppError(error)
        time.sleep(RETRY_WAIT_SECONDS)


def _error_code(response):
    try:
        return response.json()['error']['code']
    except (ValueError, KeyError, TypeError):
        return 'desconocido'
