"""Errores del estudio de IA."""


class AIUnavailable(Exception):
    """La IA no pudo responder (error de red o de la API, rechazo, búsqueda sin resultados...).

    El mensaje es seguro para mostrarlo en la interfaz: nunca incluye el detalle
    del proveedor, que se registra aparte con logger.exception.
    """

    def __init__(self, message: str = 'La IA no está disponible en este momento. Inténtalo de nuevo.'):
        super().__init__(message)
        self.message = message
