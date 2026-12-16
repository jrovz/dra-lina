"""Puente al cliente de Claude (app/services/ai/client.py).

Se conserva para que utils/ siga importando desde aquí; la opción B lo elimina.
"""
from app.services.ai.client import create, parse, text_of  # noqa: F401
from app.services.ai.errors import AIUnavailable  # noqa: F401
from app.services.ai.models import default_model  # noqa: F401
