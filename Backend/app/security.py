"""
Utilidades de seguridad: autorización por rol, auditoría y sanitización de HTML.
"""
import logging
from functools import wraps

import nh3
from flask import jsonify
from flask_jwt_extended import get_jwt_identity, verify_jwt_in_request

audit_logger = logging.getLogger('audit')

ADMIN_ROLE = 'admin'


def admin_required(fn):
    """Exige un access token válido de un usuario que siga existiendo con rol admin.

    El rol se lee de la base de datos (no del claim) para que un cambio de rol o
    un borrado de usuario surta efecto sin esperar a que caduque el token.
    """
    @wraps(fn)
    def wrapper(*args, **kwargs):
        verify_jwt_in_request()
        from app.extensions import db
        from app.models import User

        identity = get_jwt_identity()
        user = db.session.get(User, int(identity)) if str(identity).isdigit() else None
        if user is None or user.role != ADMIN_ROLE:
            audit_logger.warning("Acceso denegado a endpoint admin (user_id=%s)", identity)
            return jsonify({'error': 'Permisos insuficientes'}), 403
        return fn(*args, **kwargs)
    return wrapper


def audit(action, **ids):
    """Registra una acción administrativa sin datos personales (solo ids)."""
    try:
        actor = get_jwt_identity()
    except RuntimeError:
        actor = None
    details = ' '.join(f'{k}={v}' for k, v in ids.items())
    audit_logger.info("action=%s actor=%s %s", action, actor, details)


# --- HTML del blog ---

_ALLOWED_TAGS = {
    'p', 'br', 'hr', 'h2', 'h3', 'h4', 'strong', 'b', 'em', 'i', 'u', 's',
    'ul', 'ol', 'li', 'blockquote', 'a', 'img', 'figure', 'figcaption',
    'code', 'pre', 'table', 'thead', 'tbody', 'tr', 'th', 'td', 'sup', 'sub',
}
_ALLOWED_ATTRIBUTES = {
    'a': {'href', 'title'},
    'img': {'src', 'alt', 'title', 'width', 'height'},
    'th': {'colspan', 'rowspan'},
    'td': {'colspan', 'rowspan'},
}


def sanitize_html(html):
    """Limpia HTML con lista blanca: sin scripts, eventos ni URLs javascript:."""
    if not html:
        return html
    return nh3.clean(
        html,
        tags=_ALLOWED_TAGS,
        attributes=_ALLOWED_ATTRIBUTES,
        url_schemes={'http', 'https', 'mailto'},
        link_rel='noopener noreferrer nofollow',
    )
