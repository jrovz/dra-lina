"""
AI API v1 endpoints with rate limiting and async task support.
All endpoints require an admin JWT.
"""
import logging
from flask import request, jsonify
from . import api_v1_bp
from app.extensions import limiter
from app.security import admin_required

logger = logging.getLogger(__name__)

# Plazo total de las llamadas síncronas a Claude: por debajo del --timeout 180 de
# gunicorn y de los 180 s que espera el editor (deploy/README.md, sección 6).
SYNC_BUDGET_SECONDS = 165


def _text_model(data):
    """Modelo de texto pedido, validado contra la lista permitida.

    Devuelve (modelo, None) o (None, respuesta 400). Sin modelo → el de la configuración.
    """
    from app.services.ai import resolve_model
    try:
        return resolve_model(data.get('model')), None
    except ValueError:
        return None, (jsonify({'error': 'Modelo de IA no permitido'}), 400)


@api_v1_bp.route('/ai/research', methods=['POST'])
@admin_required
@limiter.limit('10/hour')
def ai_research():
    data = request.get_json(silent=True) or {}
    topic = data.get('topic', '')
    async_mode = data.get('async', False)

    if not topic:
        return jsonify({'error': 'Tema requerido'}), 400
    model, error = _text_model(data)
    if error:
        return error

    if async_mode:
        from app.tasks import research_topic_task
        task = research_topic_task.delay(topic, model)
        return jsonify({'task_id': task.id, 'status': 'PENDING'}), 202

    from utils.ai_services import research_topic
    from app.services.ai import AIUnavailable
    from app.services.ai.client import time_budget
    try:
        with time_budget(SYNC_BUDGET_SECONDS):
            result = research_topic(topic, model=model)
    except AIUnavailable as exc:
        return jsonify({'error': exc.message}), 502
    return jsonify({'research': result})


@api_v1_bp.route('/ai/generate-draft', methods=['POST'])
@admin_required
@limiter.limit('10/hour')
def ai_generate_draft():
    data = request.get_json(silent=True) or {}
    topic = data.get('topic', '')
    research = data.get('research')
    async_mode = data.get('async', False)

    if not topic:
        return jsonify({'error': 'Tema requerido'}), 400
    model, error = _text_model(data)
    if error:
        return error

    if async_mode:
        from app.tasks import generate_draft_task
        task = generate_draft_task.delay(topic, model, research)
        return jsonify({'task_id': task.id, 'status': 'PENDING'}), 202

    from utils.ai_services import generate_blog_draft
    from app.services.ai import AIUnavailable
    from app.services.ai.client import time_budget
    try:
        with time_budget(SYNC_BUDGET_SECONDS):
            result = generate_blog_draft(topic, model=model, research=research)
    except AIUnavailable as exc:
        return jsonify({'error': exc.message}), 502
    return jsonify({'content': result})


@api_v1_bp.route('/ai/generate-image', methods=['POST'])
@admin_required
@limiter.limit('5/hour')
def ai_generate_image():
    data = request.get_json(silent=True) or {}
    title = data.get('title', '')
    model = data.get('model', 'dall-e-3')
    async_mode = data.get('async', False)

    if not title:
        return jsonify({'error': 'Título requerido'}), 400

    if async_mode:
        from app.tasks import generate_image_task
        task = generate_image_task.delay(title, model)
        return jsonify({'task_id': task.id, 'status': 'PENDING'}), 202

    from utils.ai_services import generate_featured_image
    image_url = generate_featured_image(title, model=model)

    if image_url.startswith('error:'):
        logger.error("Image generation failed: %s", image_url)
        return jsonify({'error': 'No se pudo generar la imagen. Inténtalo de nuevo.'}), 502
    return jsonify({'image_url': image_url})


@api_v1_bp.route('/ai/refine-block', methods=['POST'])
@admin_required
@limiter.limit('30/hour')
def ai_refine_block():
    data = request.get_json(silent=True) or {}
    content = data.get('content', '')
    action = data.get('action', 'expand')
    context = data.get('context', '')

    if not content:
        return jsonify({'error': 'Contenido requerido'}), 400
    model, error = _text_model(data)
    if error:
        return error

    from utils.ai_services import refine_block_content
    from app.services.ai.client import time_budget
    with time_budget(SYNC_BUDGET_SECONDS):
        result = refine_block_content(content, action, context, model=model)

    if result.startswith('Error:'):
        logger.error("Refine block failed: %s", result)
        return jsonify({'error': 'No se pudo procesar el bloque. Inténtalo de nuevo.'}), 502
    return jsonify({'refined_content': result})


@api_v1_bp.route('/ai/seo-analyze', methods=['POST'])
@admin_required
@limiter.limit('30/hour')
def ai_seo_analyze():
    data = request.get_json(silent=True) or {}
    title = data.get('title', '')
    content = data.get('content', '')
    keywords = data.get('keywords', [])

    from utils.ai_services import analyze_seo
    result = analyze_seo(title, content, keywords)
    return jsonify(result)
