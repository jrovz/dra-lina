"""Configuración del bot: si está encendido y si le falta alguna variable."""
from flask import current_app

REQUIRED = (
    'WHATSAPP_TOKEN', 'WHATSAPP_PHONE_NUMBER_ID', 'WHATSAPP_APP_SECRET',
    'WHATSAPP_HANDOFF_CONTACT', 'PUBLIC_SITE_URL',
)


def is_enabled() -> bool:
    return bool(current_app.config['WHATSAPP_ENABLED'])


def missing() -> list[str]:
    """Variables obligatorias sin valor (solo los nombres: nunca se registran los valores)."""
    return [name for name in REQUIRED if not current_app.config.get(name)]


def site_url(path: str = '') -> str:
    return current_app.config['PUBLIC_SITE_URL'].rstrip('/') + path
