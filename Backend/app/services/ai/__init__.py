"""
Punto único de acceso a Claude para el estudio de IA del blog.

Toda llamada al modelo de texto pasa por `client.create()` o `client.parse()`.
La opción B del plan (docs/plan-ia-claude.md) moverá aquí el resto de utils/.
"""
from .errors import AIUnavailable
from .models import default_model, allowed_models, resolve_model

__all__ = ['AIUnavailable', 'default_model', 'allowed_models', 'resolve_model']
