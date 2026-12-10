"""
Ubicación de las imágenes generadas por IA (servidas en /api/v1/media/<archivo>).
"""
import os

from flask import current_app


def generated_images_dir():
    """Ruta absoluta de GENERATED_IMAGES_DIR (las rutas relativas parten de Backend/)."""
    configured = current_app.config['GENERATED_IMAGES_DIR']
    if os.path.isabs(configured):
        return configured
    backend_root = os.path.dirname(current_app.root_path)
    return os.path.join(backend_root, configured)
