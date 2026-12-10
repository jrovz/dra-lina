"""
Autenticación JWT: login, refresh, logout, me.
"""
import logging
from datetime import datetime, timezone

from flask import Blueprint, request, jsonify
from flask_jwt_extended import (
    create_access_token, create_refresh_token, decode_token,
    jwt_required, get_jwt_identity, get_jwt
)
from flask_jwt_extended.exceptions import JWTExtendedException
from jwt.exceptions import PyJWTError
from werkzeug.security import check_password_hash

from app.extensions import db, limiter

logger = logging.getLogger(__name__)
audit_logger = logging.getLogger('audit')

auth_bp = Blueprint('auth', __name__, url_prefix='/api/v1/auth')


def _user_claims(user):
    return {'role': user.role, 'username': user.username}


def _revoke(decoded_token):
    """Guarda el jti del token en la lista de revocados (idempotente)."""
    from app.models import RevokedToken

    jti = decoded_token['jti']
    if RevokedToken.is_revoked(jti):
        return
    db.session.add(RevokedToken(
        jti=jti,
        token_type=decoded_token.get('type', 'access'),
        expires_at=datetime.fromtimestamp(decoded_token['exp'], tz=timezone.utc),
    ))


@auth_bp.route('/login', methods=['POST'])
@limiter.limit('5/minute;30/hour')
def login():
    from app.models import User
    data = request.get_json(silent=True) or {}

    if not data.get('username') or not data.get('password'):
        return jsonify({'error': 'Usuario y contraseña requeridos'}), 400

    user = User.query.filter_by(username=data['username']).first()
    if not user or not check_password_hash(user.password_hash, data['password']):
        audit_logger.warning("Login fallido (ip=%s)", request.remote_addr)
        return jsonify({'error': 'Credenciales inválidas'}), 401

    access_token = create_access_token(identity=str(user.id), additional_claims=_user_claims(user))
    refresh_token = create_refresh_token(identity=str(user.id))

    audit_logger.info("Login correcto user_id=%s", user.id)
    return jsonify({
        'access_token': access_token,
        'refresh_token': refresh_token,
        'user': {
            'id': user.id,
            'username': user.username,
            'role': user.role,
            'email': user.email
        }
    })


@auth_bp.route('/refresh', methods=['POST'])
@jwt_required(refresh=True)
def refresh():
    from app.models import User

    user = db.session.get(User, int(get_jwt_identity()))
    if not user:
        return jsonify({'error': 'Usuario no encontrado'}), 401

    access_token = create_access_token(identity=str(user.id), additional_claims=_user_claims(user))
    return jsonify({'access_token': access_token})


@auth_bp.route('/logout', methods=['DELETE'])
@jwt_required()
def logout():
    """Revoca el access token actual y, si se envía, también el refresh token."""
    current = get_jwt()
    _revoke(current)

    refresh_token = (request.get_json(silent=True) or {}).get('refresh_token')
    if refresh_token:
        try:
            decoded = decode_token(refresh_token)
        except (JWTExtendedException, PyJWTError):
            decoded = None
        # Solo se revoca si pertenece al mismo usuario
        if decoded and decoded.get('type') == 'refresh' and decoded.get('sub') == current.get('sub'):
            _revoke(decoded)

    db.session.commit()
    audit_logger.info("Logout user_id=%s", current.get('sub'))
    return jsonify({'message': 'Sesión cerrada'})


@auth_bp.route('/me', methods=['GET'])
@jwt_required()
def me():
    from app.models import User
    user = db.session.get(User, int(get_jwt_identity()))
    if not user:
        return jsonify({'error': 'Usuario no encontrado'}), 404

    return jsonify({
        'id': user.id,
        'username': user.username,
        'role': user.role,
        'email': user.email
    })
