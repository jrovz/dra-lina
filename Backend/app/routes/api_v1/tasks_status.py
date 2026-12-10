"""
Task status polling endpoint for async Celery tasks.
"""
import logging
from flask import jsonify
from . import api_v1_bp
from app.security import admin_required

logger = logging.getLogger(__name__)


@api_v1_bp.route('/tasks/<task_id>')
@admin_required
def get_task_status(task_id):
    from celery.result import AsyncResult
    result = AsyncResult(task_id)

    response = {
        'task_id': task_id,
        'state': result.state,
    }

    if result.state == 'PENDING':
        response['status'] = 'Tarea en cola...'
    elif result.state == 'STARTED':
        response['status'] = 'Procesando...'
    elif result.state == 'SUCCESS':
        response['status'] = 'Completado'
        response['result'] = result.result
    elif result.state == 'FAILURE':
        response['status'] = 'Error'
        logger.error("Task %s failed: %s", task_id, result.info)
        response['error'] = 'La tarea falló. Revisa los logs del servidor.'
    else:
        response['status'] = str(result.state)

    return jsonify(response)
