"""
Public API v1 endpoints: blog, doctors, services, slots, appointments.
No authentication required.
"""
import re

from flask import request, jsonify, send_from_directory
from datetime import datetime
from sqlalchemy.exc import IntegrityError
from . import api_v1_bp
from app import privacy
from app.extensions import db, limiter
from app.serializers import (
    post_list_schema, public_post_schema, services_schema, appointment_schema
)


@api_v1_bp.route('/blog/posts')
def list_posts():
    from app.models import BlogPost
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    category = request.args.get('category')

    query = BlogPost.query.filter_by(is_published=True)
    if category:
        query = query.filter_by(category=category)

    pagination = query.order_by(BlogPost.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )

    return jsonify({
        'data': post_list_schema.dump(pagination.items),
        'pagination': {
            'page': pagination.page,
            'per_page': pagination.per_page,
            'total': pagination.total,
            'pages': pagination.pages
        }
    })


@api_v1_bp.route('/blog/posts/<slug>')
def get_post_by_slug(slug):
    from app.models import BlogPost
    post = BlogPost.query.filter_by(slug=slug, is_published=True).first()
    if not post:
        post = BlogPost.query.filter_by(id=slug, is_published=True).first() if slug.isdigit() else None
    if not post:
        return jsonify({'error': 'Post no encontrado'}), 404
    return jsonify({'data': public_post_schema.dump(post)})


@api_v1_bp.route('/doctors')
def list_doctors():
    from app.models import User, DoctorProfile
    doctors = User.query.join(DoctorProfile).filter(User.role == 'doctor').all()
    result = []
    for doc in doctors:
        profile = doc.doctor_profile
        result.append({
            'id': doc.id,
            'username': doc.username,
            'name': profile.name if profile else doc.username,
            'specialty': profile.specialty if profile else '',
            'bio': profile.bio if profile else '',
            'color': profile.color if profile else '#3b82f6'
        })
    return jsonify({'data': result})


@api_v1_bp.route('/doctors/<int:doctor_id>/slots')
def get_doctor_slots(doctor_id):
    from app.models import Service
    from app.services.booking import get_available_slots, last_bookable_date

    date_str = request.args.get('date')
    service_id = request.args.get('service_id', type=int)

    if not date_str or not service_id:
        return jsonify({'error': 'date y service_id requeridos'}), 400

    try:
        date_obj = datetime.strptime(date_str, '%Y-%m-%d').date()
    except ValueError:
        return jsonify({'error': 'Formato de fecha inválido (YYYY-MM-DD)'}), 400

    service = db.session.get(Service, service_id)
    if not service:
        return jsonify({'error': 'Servicio no encontrado'}), 404

    max_date = last_bookable_date()
    slots = (get_available_slots(doctor_id, date_obj, service.duration_minutes)
             if date_obj <= max_date else [])
    return jsonify({'data': slots, 'max_date': max_date.isoformat()})


@api_v1_bp.route('/next-slot')
def next_available_slot():
    """Primera franja libre de cualquier médico en los próximos 30 días.

    Se usa en la portada. Query opcional: service_id (por defecto, el servicio más corto).
    """
    from datetime import timedelta
    from app.models import Service, User, DoctorProfile
    from app.services.booking import clinic_now, get_available_slots

    service_id = request.args.get('service_id', type=int)
    service = (db.session.get(Service, service_id) if service_id
               else Service.query.order_by(Service.duration_minutes, Service.id).first())
    if not service:
        return jsonify({'data': None})

    doctors = User.query.join(DoctorProfile).filter(User.role == 'doctor').order_by(User.id).all()
    now = clinic_now()
    for offset in range(30):
        day = (now + timedelta(days=offset)).date()
        best = None
        for doctor in doctors:
            slots = get_available_slots(doctor.id, day, service.duration_minutes, now=now)
            if slots and (best is None or slots[0] < best[1]):
                best = (doctor, slots[0])
        if best:
            doctor, time_str = best
            return jsonify({'data': {
                'date': day.isoformat(),
                'time': time_str,
                'doctor_id': doctor.id,
                'doctor_name': doctor.doctor_profile.name,
                'service_id': service.id,
                'service_name': service.name,
            }})
    return jsonify({'data': None})


@api_v1_bp.route('/services')
def list_services():
    from app.models import Service
    all_services = Service.query.all()
    return jsonify({'data': services_schema.dump(all_services)})


# Longitudes máximas según las columnas del modelo Patient
_FIELD_LIMITS = {'name': 100, 'document_id': 30, 'phone': 20, 'email': 120}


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
    # El celular solo puede faltar en menores (lo comprueba create_appointment)
    phone = (data.get('phone') or '').strip()
    if phone and not privacy.PHONE_RE.match(phone):
        return 'Escribe un número de celular válido'
    email = (data.get('email') or '').strip()
    if email and not privacy.EMAIL_RE.match(email):
        return 'Revisa el correo electrónico o déjalo vacío'
    return None


@api_v1_bp.route('/appointments', methods=['POST'])
@limiter.limit('10/hour')
def create_appointment():
    from app.models import Patient, Appointment, Service, LegalGuardian, ConsentRecord
    from app.services.booking import check_availability, reached_booking_limit, validate_booking

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Se esperaba un objeto JSON'}), 400
    is_minor = data.get('is_minor')
    required = ['name', 'document_id', 'age', 'service_id', 'doctor_id', 'date', 'time']
    # El celular del paciente es obligatorio salvo para menores: ahí el contacto es el
    # del responsable legal.
    if is_minor is not True:
        required.insert(2, 'phone')
    for field in required:
        value = data.get(field)
        # age=0 es válido (bebés); solo se rechazan ausentes o vacíos
        if value is None or (isinstance(value, str) and not value.strip()):
            return jsonify({'error': f"Campo '{field}' requerido"}), 400

    field_error = _validate_patient_fields(data)
    if field_error:
        return jsonify({'error': field_error}), 400

    # Ley 1581: señal de menor coherente con la edad, responsable legal y autorizaciones
    age = int(data['age'])
    privacy_error = privacy.validate_minor_flag(is_minor, age)
    if privacy_error:
        return jsonify({'error': privacy_error}), 400
    guardian_data = None
    if is_minor:
        guardian_data, privacy_error = privacy.validate_guardian(data.get('guardian'), data['document_id'])
        if privacy_error:
            return jsonify({'error': privacy_error}), 400
    privacy_error = privacy.validate_consent(data.get('consent'))
    if privacy_error:
        return jsonify({'error': privacy_error}), 400

    try:
        start_time = datetime.strptime(f"{data['date']}T{data['time']}", '%Y-%m-%dT%H:%M')
        doctor_id = int(data['doctor_id'])
        service_id = int(data['service_id'])
    except (TypeError, ValueError):
        return jsonify({'error': 'Formato de fecha/hora o identificadores inválidos'}), 400

    service = db.session.get(Service, service_id)
    if not service:
        return jsonify({'error': 'Servicio no encontrado'}), 404

    booking_error = validate_booking(doctor_id, service, start_time)
    if booking_error:
        message, status = booking_error
        return jsonify({'error': message}), status
    # validate_booking ya cubre el solape dentro de la jornada; esto cubre citas que
    # empiezan antes de la jornada y terminan dentro de ella.
    if not check_availability(doctor_id, start_time, service.duration_minutes):
        return jsonify({'error': 'El horario seleccionado ya no está disponible'}), 409

    document_id = data['document_id'].strip()
    booked_name = data['name'].strip()
    phone = (data.get('phone') or '').strip() or None
    email = (data.get('email') or '').strip() or None
    patient = Patient.query.filter_by(document_id=document_id).first()
    if patient and reached_booking_limit(patient.id):
        return jsonify({'error': 'No podemos agendar más citas en línea con este documento. '
                                 'Comunícate con el consultorio.'}), 422
    if not patient:
        patient = Patient(name=booked_name, document_id=document_id, email=email, phone=phone, age=age)
        db.session.add(patient)
    # Un paciente existente NO se modifica desde el formulario público (OWASP-A01-002):
    # cualquiera que conozca el documento podría cambiar sus datos de contacto.
    # Lo que escribió queda en la cita, y los cambios de la ficha los hace la administración.

    appt = Appointment(
        patient=patient,
        service_id=service.id,
        doctor_id=doctor_id,
        start_time=start_time,
        is_minor=is_minor,
        booked_name=booked_name,
        contact_phone=phone,
        contact_email=email,
    )
    db.session.add(appt)

    guardian = None
    if guardian_data:
        guardian = LegalGuardian(appointment=appt, **guardian_data)
        db.session.add(guardian)

    # Prueba de la autorización, en la misma transacción que la cita
    consent = data['consent']
    db.session.add(ConsentRecord(
        patient=patient,
        appointment=appt,
        policy_version=privacy.policy_version(),
        scope_general=True,
        scope_sensitive=True,
        scope_reminders=bool(consent.get('reminders', False)),
        granted_by='representante' if is_minor else 'titular',
        guardian=guardian,
        ip_hash=privacy.ip_hash(),
        user_agent=privacy.user_agent(),
        text_hash=privacy.text_hash(is_minor),
    ))
    try:
        db.session.commit()
    except IntegrityError:
        # Otra reserva ocupó la misma franja entre la comprobación y el guardado
        db.session.rollback()
        return jsonify({'error': 'El horario seleccionado ya no está disponible'}), 409

    return jsonify({
        'data': appointment_schema.dump({
            'id': appt.id,
            # Lo que escribió quien reserva, nunca el nombre de la ficha: si no, bastaría
            # con conocer un documento para averiguar de quién es.
            'patient_name': booked_name,
            'service_name': service.name,
            'start_time': appt.start_time,
            'status': appt.status,
            'is_minor': appt.is_minor,
            'created_at': appt.created_at
        })
    }), 201


@api_v1_bp.route('/privacy/consent')
def consent_texts():
    """Textos de autorización y versión vigente de la política (Ley 1581)."""
    return jsonify({'data': privacy.consent_payload()})


@api_v1_bp.route('/privacy/policy')
def privacy_policy():
    """Política de Tratamiento de la Información vigente, con su versión (Ley 1581)."""
    from app.privacy_policy import policy_payload
    return jsonify({'data': policy_payload()})


_MEDIA_NAME = re.compile(r'^[A-Za-z0-9_-]+\.(png|jpg|jpeg|webp)$')


@api_v1_bp.route('/media/<filename>')
def media(filename):
    """Imágenes generadas por IA para los artículos del blog."""
    from app.media import generated_images_dir

    if not _MEDIA_NAME.match(filename):
        return jsonify({'error': 'Recurso no encontrado'}), 404
    return send_from_directory(generated_images_dir(), filename, max_age=86400)
