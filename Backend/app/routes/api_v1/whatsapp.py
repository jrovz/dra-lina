"""Webhook de WhatsApp: Meta entrega aquí los mensajes que recibe el consultorio."""
import hmac
import logging

from flask import Response, current_app, jsonify, request

from app.extensions import limiter
from app.services.whatsapp import inbox, settings
from . import api_v1_bp

logger = logging.getLogger(__name__)

MAX_BODY_BYTES = 3 * 1024 * 1024


@api_v1_bp.route('/whatsapp/webhook', methods=['GET'])
@limiter.limit('30/hour')
def whatsapp_verify():
    """Verificación inicial: Meta envía la clave acordada y espera de vuelta su `challenge`."""
    expected = current_app.config['WHATSAPP_VERIFY_TOKEN']
    received = request.args.get('hub.verify_token', '')
    if (not expected or request.args.get('hub.mode') != 'subscribe'
            or not hmac.compare_digest(expected.encode(), received.encode())):
        return jsonify({'error': 'Verificación rechazada'}), 403
    return Response(request.args.get('hub.challenge', ''), mimetype='text/plain')


@api_v1_bp.route('/whatsapp/webhook', methods=['POST'])
@limiter.exempt  # el límite general (200/hora) bloquearía a Meta; aquí manda la firma
def whatsapp_receive():
    if (request.content_length or 0) > MAX_BODY_BYTES:
        return jsonify({'error': 'Mensaje demasiado grande'}), 413
    if not inbox.valid_signature(request.get_data(), request.headers.get('X-Hub-Signature-256')):
        return jsonify({'error': 'Firma inválida'}), 403
    if not settings.is_enabled():
        return jsonify({'status': 'apagado'})
    missing = settings.missing()
    if missing:
        logger.error('El bot de WhatsApp está encendido pero faltan variables: %s', ', '.join(missing))
        return jsonify({'error': 'Configuración incompleta'}), 503
    try:
        inbox.receive(request.get_json(force=True, silent=True))
    except Exception as exc:
        # Solo el tipo: el detalle podría incluir el mensaje. Con 503, Meta lo reintenta.
        logger.error('No se pudo encolar un mensaje de WhatsApp (%s)', type(exc).__name__)
        return jsonify({'error': 'Servicio no disponible'}), 503
    return jsonify({'status': 'ok'})
