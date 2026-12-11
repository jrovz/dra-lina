"""
Dra. Lina Web Application Factory.
"""
import os
import logging
from flask import Flask, jsonify
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix
from .config import config
from .extensions import db, migrate, jwt, cors, limiter


def create_app(config_name=None):
    """
    Application Factory.
    
    Args:
        config_name: Nombre de la configuración ('development', 'production', 'testing').
                     Si no se especifica, se usa FLASK_ENV o 'development'.
    """
    if config_name is None:
        # Por defecto, producción: un despliegue sin FLASK_ENV no debe quedar en modo debug.
        config_name = os.getenv('FLASK_ENV', 'production')

    app = Flask(__name__)
    app.config.from_object(config[config_name])

    missing = [key for key in app.config.get('REQUIRED_SETTINGS', ()) if not app.config.get(key)]
    if missing:
        raise RuntimeError(f"Faltan variables de entorno obligatorias: {', '.join(missing)}")

    # Configure logging
    log_level = logging.DEBUG if app.debug else logging.INFO
    logging.basicConfig(
        level=log_level,
        format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )

    if app.config['PROXY_COUNT'] > 0:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=app.config['PROXY_COUNT'])

    # Initialize extensions
    db.init_app(app)
    migrate.init_app(app, db)
    jwt.init_app(app)
    cors.init_app(app, origins=app.config['CORS_ORIGINS'])
    limiter.init_app(app)

    # JWT blocklist check
    @jwt.token_in_blocklist_loader
    def check_if_token_revoked(jwt_header, jwt_payload):
        from .models import RevokedToken
        return RevokedToken.is_revoked(jwt_payload['jti'])

    # API blueprints (el frontend es la app Next.js)
    from .routes.auth import auth_bp
    from .routes.api_v1 import api_v1_bp
    app.register_blueprint(auth_bp)
    app.register_blueprint(api_v1_bp)

    # Errores siempre en JSON (no hay plantillas en el backend)
    @app.errorhandler(HTTPException)
    def http_error(error):
        messages = {
            400: 'Solicitud inválida',
            401: 'No autenticado',
            403: 'Permisos insuficientes',
            404: 'Recurso no encontrado',
            405: 'Método no permitido',
            415: 'Se esperaba un cuerpo JSON',
            429: 'Demasiadas solicitudes. Intenta de nuevo más tarde.',
        }
        response = error.get_response()  # conserva cabeceras como Allow o Retry-After
        response.data = jsonify({'error': messages.get(error.code, error.name)}).get_data()
        response.content_type = 'application/json'
        return response

    @app.errorhandler(Exception)
    def internal_error(error):
        db.session.rollback()
        app.logger.exception("Error no controlado")
        return jsonify({'error': 'Error interno del servidor'}), 500

    from .cli import register_cli
    register_cli(app)

    # Health check
    @app.route('/api/health')
    def health():
        return jsonify({'status': 'ok'})

    # Import models for Alembic
    from . import models  # noqa: F401

    return app

