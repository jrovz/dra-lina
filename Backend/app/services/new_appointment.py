"""
Alta de citas: lo común a la reserva pública y a las que registra el consultorio en el panel.
"""
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.exc import IntegrityError

from app import privacy
from app.extensions import db

# Longitudes máximas según las columnas del modelo Patient
_FIELD_LIMITS = {'name': 100, 'document_id': 30, 'phone': 20, 'email': 120}


@dataclass
class Booking:
    name: str
    document_id: str
    age: int
    phone: str | None
    email: str | None
    is_minor: bool
    guardian: dict | None
    reminders: bool
    service: object
    doctor_id: int
    start_time: datetime


def _validate_patient_fields(data):
    for field, limit in _FIELD_LIMITS.items():
        value = data.get(field)
        if value is not None and (not isinstance(value, str) or len(value.strip()) > limit):
            return f"Campo '{field}' inválido (máximo {limit} caracteres)"
    try:
        age = int(data['age'])
    except (TypeError, ValueError):
        return "Campo 'age' inválido"
    if not 0 <= age <= 120:
        return "Campo 'age' fuera de rango"
    # El celular solo puede faltar en menores y en citas traídas de SICME (lo comprueba parse_booking)
    phone = (data.get('phone') or '').strip()
    if phone and not privacy.PHONE_RE.match(phone):
        return 'Escribe un número de celular válido'
    email = (data.get('email') or '').strip()
    if email and not privacy.EMAIL_RE.match(email):
        return 'Revisa el correo electrónico o déjalo vacío'
    return None


def parse_booking(data, from_sicme=False):
    """Valida el cuerpo de una cita nueva. Devuelve (Booking, None) o (None, (mensaje, status)).

    `from_sicme`: la cita ya existía en SICME. No se exigen celular, responsable legal ni
    autorizaciones, porque puede que no se tengan a mano y aquí nadie las otorgó.
    """
    from app.models import Service

    if not isinstance(data, dict):
        return None, ('Se esperaba un objeto JSON', 400)
    is_minor = data.get('is_minor')
    required = ['name', 'document_id', 'age', 'service_id', 'doctor_id', 'date', 'time']
    # El celular del paciente es obligatorio salvo para menores: ahí el contacto es el
    # del responsable legal.
    if is_minor is not True and not from_sicme:
        required.insert(2, 'phone')
    for field in required:
        value = data.get(field)
        # age=0 es válido (bebés); solo se rechazan ausentes o vacíos
        if value is None or (isinstance(value, str) and not value.strip()):
            return None, (f"Campo '{field}' requerido", 400)

    error = _validate_patient_fields(data)
    if error:
        return None, (error, 400)

    # Ley 1581: señal de menor coherente con la edad, responsable legal y autorizaciones
    age = int(data['age'])
    error = privacy.validate_minor_flag(is_minor, age)
    if error:
        return None, (error, 400)
    guardian = None
    if not from_sicme:
        if is_minor:
            guardian, error = privacy.validate_guardian(data.get('guardian'), data['document_id'])
            if error:
                return None, (error, 400)
        error = privacy.validate_consent(data.get('consent'))
        if error:
            return None, (error, 400)

    try:
        start_time = datetime.strptime(f"{data['date']}T{data['time']}", '%Y-%m-%dT%H:%M')
        doctor_id = int(data['doctor_id'])
        service_id = int(data['service_id'])
    except (TypeError, ValueError):
        return None, ('Formato de fecha/hora o identificadores inválidos', 400)

    service = db.session.get(Service, service_id)
    if not service:
        return None, ('Servicio no encontrado', 404)

    return Booking(
        name=data['name'].strip(),
        document_id=data['document_id'].strip(),
        age=age,
        phone=(data.get('phone') or '').strip() or None,
        email=(data.get('email') or '').strip() or None,
        is_minor=is_minor,
        guardian=guardian,
        reminders=not from_sicme and bool(data['consent'].get('reminders', False)),
        service=service,
        doctor_id=doctor_id,
        start_time=start_time,
    ), None


def save_booking(booking, consent=None, **appointment_fields):
    """Guarda paciente, cita, responsable y autorización en una sola transacción.

    `consent`: datos propios del canal para ConsentRecord; None = no se registra autorización.
    Devuelve la cita, o None si otra ocupó la misma hora entre la comprobación y el guardado.
    """
    from app.models import Appointment, ConsentRecord, LegalGuardian, Patient

    patient = Patient.query.filter_by(document_id=booking.document_id).first()
    if not patient:
        patient = Patient(name=booking.name, document_id=booking.document_id, email=booking.email,
                          phone=booking.phone, age=booking.age)
        db.session.add(patient)
    # Un paciente existente NO se modifica al crear una cita (OWASP-A01-002): cualquiera que
    # conozca el documento podría cambiar sus datos de contacto. Lo que se escribió queda en
    # la cita, y los cambios de la ficha los hace la administración.

    appt = Appointment(
        patient=patient,
        service_id=booking.service.id,
        doctor_id=booking.doctor_id,
        start_time=booking.start_time,
        is_minor=booking.is_minor,
        booked_name=booking.name,
        contact_phone=booking.phone,
        contact_email=booking.email,
        **appointment_fields,
    )
    db.session.add(appt)

    guardian = None
    if booking.guardian:
        guardian = LegalGuardian(appointment=appt, **booking.guardian)
        db.session.add(guardian)

    if consent is not None:
        db.session.add(ConsentRecord(
            patient=patient,
            appointment=appt,
            policy_version=privacy.policy_version(),
            scope_general=True,
            scope_sensitive=True,
            scope_reminders=booking.reminders,
            granted_by='representante' if booking.is_minor else 'titular',
            guardian=guardian,
            text_hash=privacy.text_hash(booking.is_minor),
            **consent,
        ))
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return None
    return appt
