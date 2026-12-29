"""
Configuración de la aplicación Flask.
Clases para diferentes entornos: Development, Production, Testing.
"""
import os
from datetime import timedelta
from dotenv import load_dotenv

load_dotenv()


class Config:
    """Configuración base."""
    # Sin valores por defecto: cada entorno los define o falla al arrancar.
    SECRET_KEY = os.getenv('SECRET_KEY')
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # JWT
    JWT_SECRET_KEY = os.getenv('JWT_SECRET_KEY')
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=1)
    JWT_REFRESH_TOKEN_EXPIRES = timedelta(days=7)

    # Rate Limiting
    RATELIMIT_STORAGE_URI = os.getenv('REDIS_URL', 'memory://')
    RATELIMIT_DEFAULT = '200/hour'

    # CORS
    CORS_ORIGINS = [o.strip() for o in os.getenv('CORS_ORIGINS', '').split(',') if o.strip()]

    # Variables que deben existir para arrancar (se validan en create_app)
    REQUIRED_SETTINGS = ()

    # Celery
    CELERY_BROKER_URL = os.getenv('REDIS_URL', 'redis://localhost:6379/0')
    CELERY_RESULT_BACKEND = os.getenv('REDIS_URL', 'redis://localhost:6379/0')

    # Versión vigente de la Política de Tratamiento de Datos (Ley 1581). Cada
    # autorización guarda la versión que aceptó el titular; al cambiar el texto,
    # se sube la versión. "borrador" = textos pendientes de revisión legal.
    PRIVACY_POLICY_VERSION = os.getenv('PRIVACY_POLICY_VERSION', '2026-12-borrador')
    # Datos del responsable del tratamiento (decisión D1 del plan de habeas data).
    # Vacíos = pendientes: la página /privacidad los muestra como «pendiente».
    PRIVACY_EFFECTIVE_DATE = os.getenv('PRIVACY_EFFECTIVE_DATE', '')  # AAAA-MM-DD
    PRIVACY_CONTROLLER_NAME = os.getenv('PRIVACY_CONTROLLER_NAME', 'Lina María Valencia Arias')
    PRIVACY_CONTROLLER_DOCUMENT = os.getenv('PRIVACY_CONTROLLER_DOCUMENT', '')  # cédula o NIT
    PRIVACY_CONTACT_ADDRESS = os.getenv('PRIVACY_CONTACT_ADDRESS', 'Rovira, Tolima, Colombia')
    PRIVACY_CONTACT_EMAIL = os.getenv('PRIVACY_CONTACT_EMAIL', '')
    PRIVACY_CONTACT_PHONE = os.getenv('PRIVACY_CONTACT_PHONE', '')
    PRIVACY_HOSTING_PROVIDER = os.getenv('PRIVACY_HOSTING_PROVIDER', '')  # D5: proveedor y país del VPS
    # D3: meses sin citas tras los que se anonimiza un paciente (purga de la fase E)
    PATIENT_RETENTION_MONTHS = int(os.getenv('PATIENT_RETENTION_MONTHS', '24'))
    # Días que se guardan los logs del servidor (con IP) y las copias de seguridad.
    # Deben coincidir con logrotate y con el script de copias del VPS (deploy/).
    LOG_RETENTION_DAYS = int(os.getenv('LOG_RETENTION_DAYS', '90'))
    BACKUP_RETENTION_DAYS = int(os.getenv('BACKUP_RETENTION_DAYS', '30'))

    # Zona horaria de la clínica: las citas se guardan en hora local sin zona
    CLINIC_TIMEZONE = os.getenv('CLINIC_TIMEZONE', 'America/Bogota')

    # Límites de la reserva en línea: antelación máxima y citas activas por documento
    BOOKING_MAX_DAYS_AHEAD = int(os.getenv('BOOKING_MAX_DAYS_AHEAD', '90'))
    BOOKING_MAX_ACTIVE_PER_PATIENT = int(os.getenv('BOOKING_MAX_ACTIVE_PER_PATIENT', '3'))

    # Nº de proxies de confianza delante de Flask (Next.js, Nginx...). Se usa para
    # leer la IP real del cliente en X-Forwarded-For (límites de peticiones).
    # 0 = conexión directa. No subirlo si Flask está expuesto sin proxy (sería falsificable).
    PROXY_COUNT = int(os.getenv('PROXY_COUNT', '0'))

    # Estudio de IA (Claude): AI_TEXT_MODEL, AI_TEXT_MODELS y AI_TRUSTED_DOMAINS se leen
    # del entorno en app/services/ai/ (models.py y search.py), para que valgan igual en
    # Celery. Valores por defecto y uso: deploy/README.md, sección 6.

    # Bot de WhatsApp (docs/plan-chatbot-whatsapp.md; variables en deploy/README.md, sección 7).
    # Apagado salvo que WHATSAPP_ENABLED sea 1. El modelo (AI_BOT_MODEL) se lee en services/ai/models.py.
    WHATSAPP_ENABLED = os.getenv('WHATSAPP_ENABLED', '').strip().lower() in ('1', 'true', 'si', 'sí')
    WHATSAPP_TOKEN = os.getenv('WHATSAPP_TOKEN', '')
    WHATSAPP_PHONE_NUMBER_ID = os.getenv('WHATSAPP_PHONE_NUMBER_ID', '')
    WHATSAPP_APP_SECRET = os.getenv('WHATSAPP_APP_SECRET', '')
    WHATSAPP_VERIFY_TOKEN = os.getenv('WHATSAPP_VERIFY_TOKEN', '')
    WHATSAPP_API_VERSION = os.getenv('WHATSAPP_API_VERSION', 'v27.0')
    # A quién pasa el bot, tal como lo leerá el paciente: "300 000 0000, lunes a viernes de 8 a 5"
    WHATSAPP_HANDOFF_CONTACT = os.getenv('WHATSAPP_HANDOFF_CONTACT', '')
    # Mensajes respondidos al día por persona y en total (tope de gasto)
    WHATSAPP_DAILY_PER_USER = int(os.getenv('WHATSAPP_DAILY_PER_USER', '30'))
    WHATSAPP_DAILY_TOTAL = int(os.getenv('WHATSAPP_DAILY_TOTAL', '500'))
    # Dirección pública de la web (https://...), para los enlaces que envía el bot
    PUBLIC_SITE_URL = os.getenv('PUBLIC_SITE_URL', '')

    # Generated images (local disk)
    GENERATED_IMAGES_DIR = os.getenv('GENERATED_IMAGES_DIR', 'static/generated_images')


class DevelopmentConfig(Config):
    """Configuración para desarrollo."""
    DEBUG = True
    SQLALCHEMY_DATABASE_URI = os.getenv('DATABASE_URL', 'sqlite:///dra_lina.db')
    # Claves solo válidas en local; nunca se usan en producción.
    SECRET_KEY = os.getenv('SECRET_KEY') or 'dev-only-insecure-secret-key'
    JWT_SECRET_KEY = os.getenv('JWT_SECRET_KEY') or 'dev-only-insecure-jwt-secret-key'
    CORS_ORIGINS = Config.CORS_ORIGINS or ['http://localhost:3000']
    PROXY_COUNT = int(os.getenv('PROXY_COUNT', '1'))  # el proxy de `next dev`


class ProductionConfig(Config):
    """Configuración para producción."""
    DEBUG = False
    SQLALCHEMY_DATABASE_URI = os.getenv('DATABASE_URL')
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(minutes=30)
    RATELIMIT_STORAGE_URI = os.getenv('REDIS_URL', 'redis://localhost:6379/0')
    REQUIRED_SETTINGS = ('SECRET_KEY', 'JWT_SECRET_KEY', 'SQLALCHEMY_DATABASE_URI', 'CORS_ORIGINS')


class TestingConfig(Config):
    """Configuración para tests."""
    TESTING = True
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    SECRET_KEY = 'test-secret-key-not-for-production'
    JWT_SECRET_KEY = 'test-jwt-secret-key-not-for-production'
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(minutes=5)
    RATELIMIT_ENABLED = False
    PRIVACY_POLICY_VERSION = 'test-v1'
    WHATSAPP_ENABLED = False


config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'testing': TestingConfig,
    'default': ProductionConfig
}

