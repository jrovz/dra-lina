"""
WSGI Entry Point.
Uso: gunicorn wsgi:app
"""
from app import create_app

app = create_app()

if __name__ == '__main__':
    app.run()  # el modo debug lo decide la configuración (FLASK_ENV)
