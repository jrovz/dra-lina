"""Modelos de texto permitidos, leídos de la configuración (variables de entorno).

Se leen en cada llamada para que valgan igual en Flask, en Celery y en las pruebas.
"""
import os

DEFAULT_TEXT_MODEL = 'claude-opus-5-5'
DEFAULT_TEXT_MODELS = 'claude-opus-5-5,claude-sonnet-5-5'


# El bot de WhatsApp usa su propio modelo, fuera de la lista del editor del blog.
DEFAULT_BOT_MODEL = 'claude-haiku-5-5'


def bot_model() -> str:
    return (os.getenv('AI_BOT_MODEL') or DEFAULT_BOT_MODEL).strip()


def allowed_models() -> list[str]:
    models = [m.strip() for m in (os.getenv('AI_TEXT_MODELS') or '').split(',') if m.strip()]
    return models or DEFAULT_TEXT_MODELS.split(',')


def default_model() -> str:
    model = (os.getenv('AI_TEXT_MODEL') or DEFAULT_TEXT_MODEL).strip()
    allowed = allowed_models()
    # Una configuración incoherente no debe dejar pasar un modelo fuera de la lista.
    return model if model in allowed else allowed[0]


def resolve_model(name: str | None) -> str:
    """Devuelve el modelo pedido si está permitido, o el de la configuración si no llega ninguno.

    Lanza ValueError si el modelo no está en la lista permitida.
    """
    if not name:
        return default_model()
    if name not in allowed_models():
        raise ValueError(f'Modelo no permitido: {name}')
    return name
