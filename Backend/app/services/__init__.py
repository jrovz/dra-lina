"""
Services package initialization.

Las funciones de IA no se reexportan aquí: importarlas al cargar el paquete
crea un ciclo con app.services.ai. Se importan desde utils.ai_services.
"""
from .booking import (
    get_available_slots,
    check_availability,
    validate_booking,
)
