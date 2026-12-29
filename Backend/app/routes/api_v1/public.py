"""
Public API v1 endpoints: blog, doctors, services, slots, appointments.
No authentication required.
"""
import re

from flask import request, jsonify, send_from_directory
from datetime import datetime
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
    from app.services.booking import closed_reason, get_available_slots, last_bookable_date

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
    # El motivo de un bloqueo es interno; el nombre del festivo sí se puede mostrar
    closed = closed_reason(doctor_id, date_obj)
    return jsonify({
        'data': slots,
        'max_date': max_date.isoformat(),
        'closed': closed[0] if closed else None,
        'holiday': closed[1] if closed and closed[0] == 'festivo' else None,
    })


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


@api_v1_bp.route('/appointments', methods=['POST'])
@limiter.limit('10/hour')
def create_appointment():
    from app.models import Patient
    from app.services.booking import reached_booking_limit, validate_booking
    from app.services.new_appointment import parse_booking, save_booking

    booking, error = parse_booking(request.get_json(silent=True))
    error = error or validate_booking(booking.doctor_id, booking.service, booking.start_time)
    if error:
        message, status = error
        return jsonify({'error': message}), status

    patient = Patient.query.filter_by(document_id=booking.document_id).first()
    if patient and reached_booking_limit(patient.id):
        return jsonify({'error': 'No podemos agendar más citas en línea con este documento. '
                                 'Comunícate con el consultorio.'}), 422

    appt = save_booking(booking, consent={
        'channel': 'web', 'ip_hash': privacy.ip_hash(), 'user_agent': privacy.user_agent(),
    })
    if appt is None:
        return jsonify({'error': 'El horario seleccionado ya no está disponible'}), 409

    return jsonify({
        'data': appointment_schema.dump({
            'id': appt.id,
            # Lo que escribió quien reserva, nunca el nombre de la ficha: si no, bastaría
            # con conocer un documento para averiguar de quién es.
            'patient_name': booking.name,
            'service_name': booking.service.name,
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
