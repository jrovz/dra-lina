"""
Protección de datos personales (Ley 1581 de 2012): textos de autorización,
validación de la reserva de menores y prueba de la autorización.

Los textos viven aquí y el frontend los pide a la API, para que lo que ve el
titular y lo que se registra como prueba salgan de la misma fuente.

BORRADOR: los textos están pendientes de revisión legal (ver docs/plan-habeas-data.md).
"""
import hashlib
import hmac
import re

from flask import current_app, request

ADULT_AGE = 18

CONSENT_TEXTS = {
    'general': (
        'Autorizo de manera previa, expresa e informada el tratamiento de mis datos '
        'personales, o los del menor de edad que represento, para agendar, confirmar y '
        'gestionar citas médicas, conforme a la Política de Tratamiento de la Información.'
    ),
    'sensitive': (
        'Autorizo de forma explícita el tratamiento de datos de salud (datos sensibles), '
        'como el servicio médico que solicito. Sé que entregar datos sensibles es '
        'facultativo: si no lo autorizo, puedo agendar la cita por teléfono.'
    ),
    'reminders': (
        'Acepto recibir recordatorios de mis citas por WhatsApp o correo electrónico '
        '(opcional).'
    ),
    'guardian_declaration': (
        'Declaro que soy el padre, la madre o el representante legal del menor y que '
        'lo acompañaré a la consulta.'
    ),
}

DOCUMENT_TYPE_LABELS = {
    'CC': 'Cédula de ciudadanía',
    'CE': 'Cédula de extranjería',
    'PA': 'Pasaporte',
    'PPT': 'Permiso por Protección Temporal',
}

RELATIONSHIP_LABELS = {
    'madre': 'Madre',
    'padre': 'Padre',
    'tutor_legal': 'Tutor legal',
    'otro_representante': 'Otro representante legal',
}

# Cómo se obtuvo la autorización. Las de teléfono y presenciales las registra el consultorio.
CONSENT_CHANNELS = {
    'web': 'En la web',
    'telefono': 'Por teléfono',
    'presencial': 'En el consultorio',
}
STAFF_CONSENT_CHANNELS = ('telefono', 'presencial')

# --- Solicitudes de los titulares (Ley 1581 arts. 14 y 15) ---
# kind: 'consulta' (10 días hábiles, prórroga de 5) o 'reclamo' (15, prórroga de 8)
REQUEST_TYPES = {
    'consulta': {'label': 'Conocer qué datos tienen sobre mí', 'kind': 'consulta'},
    'prueba_autorizacion': {'label': 'Pedir copia de la autorización que di', 'kind': 'consulta'},
    'actualizacion': {'label': 'Actualizar o corregir mis datos', 'kind': 'reclamo'},
    'revocatoria': {'label': 'Revocar la autorización', 'kind': 'reclamo'},
    'supresion': {'label': 'Eliminar mis datos', 'kind': 'reclamo'},
    'queja': {'label': 'Presentar una queja o reclamo', 'kind': 'reclamo'},
}
# Tipos en los que hay que contar qué se pide
REQUEST_TYPES_NEED_DESCRIPTION = ('actualizacion', 'queja')
REQUEST_DEADLINES = {'consulta': 10, 'reclamo': 15}
REQUEST_EXTENSIONS = {'consulta': 5, 'reclamo': 8}
REQUEST_STATUSES = {
    'recibida': 'Recibida',
    'en_tramite': 'En trámite',
    'respondida': 'Respondida',
    'rechazada': 'Rechazada',
}
REQUEST_OPEN_STATUSES = ('recibida', 'en_tramite')

PHONE_RE = re.compile(r'^[0-9 +()-]{7,20}$')
EMAIL_RE = re.compile(r'^\S+@\S+\.\S+$')
DOCUMENT_RE = re.compile(r'^[A-Za-z0-9-]{3,30}$')


def policy_version():
    return current_app.config['PRIVACY_POLICY_VERSION']


def consent_payload():
    """Lo que el frontend necesita para mostrar las autorizaciones."""
    return {
        'policy_version': policy_version(),
        'texts': CONSENT_TEXTS,
        # Listas (no objetos): jsonify ordena las claves y el orden de las opciones importa
        'document_types': [{'value': k, 'label': v} for k, v in DOCUMENT_TYPE_LABELS.items()],
        'relationships': [{'value': k, 'label': v} for k, v in RELATIONSHIP_LABELS.items()],
        'adult_age': ADULT_AGE,
    }


def text_hash(is_minor):
    """SHA-256 de los textos de autorización mostrados (prueba de qué se aceptó)."""
    keys = ['general', 'sensitive', 'reminders'] + (['guardian_declaration'] if is_minor else [])
    joined = '\n'.join(f'{k}:{CONSENT_TEXTS[k]}' for k in keys)
    return hashlib.sha256(f'{policy_version()}\n{joined}'.encode()).hexdigest()


def ip_hash():
    """HMAC de la IP con la SECRET_KEY: sirve como prueba sin guardar la IP en claro."""
    ip = request.remote_addr or ''
    key = (current_app.config.get('SECRET_KEY') or '').encode()
    return hmac.new(key, ip.encode(), hashlib.sha256).hexdigest()


def user_agent():
    return (request.headers.get('User-Agent') or '')[:200] or None


def _text(value, limit):
    return isinstance(value, str) and value.strip() and len(value.strip()) <= limit


def validate_consent(consent):
    """Devuelve un mensaje de error o None. Exige las dos autorizaciones obligatorias."""
    if not isinstance(consent, dict):
        return 'Debes aceptar las autorizaciones de tratamiento de datos'
    if consent.get('policy_version') != policy_version():
        return ('La política de tratamiento de datos se actualizó. '
                'Recarga la página y revisa las autorizaciones de nuevo.')
    if consent.get('general') is not True:
        return 'Debes autorizar el tratamiento de tus datos personales'
    if consent.get('sensitive') is not True:
        return ('Debes autorizar el tratamiento de datos de salud para agendar en línea. '
                'Si prefieres no hacerlo, agenda por teléfono.')
    if not isinstance(consent.get('reminders', False), bool):
        return "Campo 'consent.reminders' inválido"
    return None


def validate_minor_flag(is_minor, age):
    """La señal de menor y la edad nunca se contradicen: el backend no decide en silencio."""
    if not isinstance(is_minor, bool):
        return "Indica si la cita es para un menor de edad (campo 'is_minor')"
    if is_minor and age >= ADULT_AGE:
        return (f'Marcaste que la cita es para un menor de edad, pero la edad es {age} años. '
                'Revisa la edad o cambia la opción.')
    if not is_minor and age < ADULT_AGE:
        return (f'La edad indicada ({age} años) corresponde a un menor de edad. '
                'Marca que la cita es para un menor y completa los datos del responsable legal.')
    return None


def validate_guardian(guardian, patient_document):
    """Valida los datos del responsable legal. Devuelve (datos_limpios, error)."""
    from app.models import LegalGuardian

    if not isinstance(guardian, dict):
        return None, 'Faltan los datos del responsable legal que acompaña al menor'
    if not _text(guardian.get('full_name'), 100):
        return None, 'Escribe el nombre completo del responsable legal'
    if guardian.get('document_type') not in LegalGuardian.DOCUMENT_TYPES:
        return None, 'Elige el tipo de documento del responsable legal'
    number = guardian.get('document_number')
    if not isinstance(number, str) or not DOCUMENT_RE.match(number.strip()):
        return None, 'Revisa el número de documento del responsable legal'
    if number.strip().lower() == (patient_document or '').strip().lower():
        return None, 'El documento del responsable legal no puede ser el mismo del menor'
    relationship = guardian.get('relationship')
    if relationship not in LegalGuardian.RELATIONSHIPS:
        return None, 'Indica el parentesco del responsable legal con el menor'
    detail = guardian.get('relationship_detail')
    if relationship == 'otro_representante':
        if not _text(detail, 60):
            return None, 'Describe qué tipo de representante legal eres (máximo 60 caracteres)'
        detail = detail.strip()
    else:
        detail = None
    phone = guardian.get('phone')
    if not isinstance(phone, str) or not PHONE_RE.match(phone.strip()):
        return None, 'Escribe un celular válido del responsable legal'
    email = guardian.get('email') or ''
    if not isinstance(email, str) or (email.strip() and (len(email.strip()) > 120 or not EMAIL_RE.match(email.strip()))):
        return None, 'Revisa el correo del responsable legal o déjalo vacío'
    if guardian.get('accompanies') is not True:
        return None, ('El responsable legal debe declarar que acompañará al menor '
                      'a la consulta')
    return {
        'full_name': guardian['full_name'].strip(),
        'document_type': guardian['document_type'],
        'document_number': number.strip(),
        'relationship': relationship,
        'relationship_detail': detail,
        'phone': phone.strip(),
        'email': email.strip() or None,
        'accompanies': True,
    }, None
