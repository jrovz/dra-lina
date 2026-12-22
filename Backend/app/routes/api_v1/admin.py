"""
Admin API v1 endpoints: CRUD for posts, doctors, services, appointments.
All endpoints require an admin JWT (see app.security.admin_required).
"""
import logging
from datetime import datetime, timezone
from flask import request, jsonify
from flask_jwt_extended import get_jwt_identity
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash
from . import api_v1_bp
from app.privacy import RELATIONSHIP_LABELS
from app.security import admin_required, audit, sanitize_html
from app.serializers import (
    post_schema, post_list_schema,
    doctor_schema, services_schema, service_schema,
    appointments_schema, dashboard_stats_schema
)

logger = logging.getLogger(__name__)


# --- Dashboard ---

@api_v1_bp.route('/admin/dashboard/stats')
@admin_required
def dashboard_stats():
    from app.models import BlogPost, User, Patient, Appointment, AppointmentStatus
    from app.services.booking import clinic_now
    # Las citas se guardan en hora local de la clínica: "hoy" es el de la clínica, no UTC
    today = clinic_now().date()
    today_start = datetime.combine(today, datetime.min.time())
    today_end = datetime.combine(today, datetime.max.time())
    today_query = Appointment.query.filter(
        Appointment.start_time.between(today_start, today_end),
        Appointment.status != AppointmentStatus.CANCELLED,
    )

    stats = {
        'appointments_today': today_query.count(),
        # Para verificar en recepción que quien acompaña es el responsable registrado
        'minors_today': today_query.filter(Appointment.is_minor.is_(True)).count(),
        'appointments_pending': Appointment.query.filter_by(
            status=AppointmentStatus.PENDING
        ).count(),
        'posts_published': BlogPost.query.filter_by(is_published=True).count(),
        'posts_draft': BlogPost.query.filter_by(is_published=False).count(),
        'doctors_count': User.query.filter_by(role='doctor').count(),
        'patients_count': Patient.query.count(),
    }
    # Solicitudes de los titulares abiertas y las que ya pasaron su fecha límite
    from app.models import DataRequest
    from app.privacy import REQUEST_OPEN_STATUSES
    open_requests = DataRequest.query.filter(DataRequest.status.in_(REQUEST_OPEN_STATUSES))
    stats['data_requests_open'] = open_requests.count()
    stats['data_requests_overdue'] = open_requests.filter(DataRequest.due_date < today).count()
    return jsonify({'data': dashboard_stats_schema.dump(stats)})


# --- Posts CRUD ---

@api_v1_bp.route('/admin/posts')
@admin_required
def admin_list_posts():
    from app.models import BlogPost
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)

    pagination = BlogPost.query.order_by(BlogPost.created_at.desc()).paginate(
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


REVIEW_REQUIRED_MESSAGE = (
    'Para publicar hay que confirmar que se revisó el texto completo, '
    'las fuentes y las afirmaciones médicas.'
)


def _mark_reviewed(post):
    """Guarda quién aprobó la publicación y cuándo."""
    post.reviewed_by_id = int(get_jwt_identity())
    post.reviewed_at = datetime.now(timezone.utc)


@api_v1_bp.route('/admin/posts/<int:post_id>')
@admin_required
def admin_get_post(post_id):
    """Artículo completo, publicado o no, para cargarlo en el editor."""
    from app.extensions import db
    from app.models import BlogPost

    post = db.get_or_404(BlogPost, post_id)
    return jsonify({'data': post_schema.dump(post)})


@api_v1_bp.route('/admin/posts', methods=['POST'])
@admin_required
def admin_create_post():
    from app.extensions import db
    from app.models import BlogPost

    data = request.get_json(silent=True) or {}
    if not data.get('title') or not data.get('content'):
        return jsonify({'error': 'title y content requeridos'}), 400

    if 'is_published' in data and not isinstance(data['is_published'], bool):
        return jsonify({'error': 'is_published debe ser true o false'}), 400

    # Nace como borrador salvo que se pida publicar con la revisión confirmada
    publish = data.get('is_published') is True
    if publish and data.get('review_confirmed') is not True:
        return jsonify({'error': REVIEW_REQUIRED_MESSAGE}), 400

    post = BlogPost(
        title=data['title'],
        slug=data.get('slug'),
        content=sanitize_html(data['content']),
        featured_image_url=data.get('featured_image_url', ''),
        seo_keywords=data.get('seo_keywords', ''),
        references=data.get('references', ''),
        category=data.get('category'),
        author_id=int(get_jwt_identity()),
        is_published=publish,
    )
    if publish:
        _mark_reviewed(post)
    db.session.add(post)
    db.session.commit()
    audit('post.create', post_id=post.id)
    if publish:
        audit('post.publish', post_id=post.id)
    return jsonify({'data': post_schema.dump(post)}), 201


@api_v1_bp.route('/admin/posts/<int:post_id>', methods=['PUT'])
@admin_required
def admin_update_post(post_id):
    from app.extensions import db
    from app.models import BlogPost

    post = db.get_or_404(BlogPost, post_id)
    data = request.get_json(silent=True) or {}

    if 'is_published' in data and not isinstance(data['is_published'], bool):
        return jsonify({'error': 'is_published debe ser true o false'}), 400

    # Todo guardado que deje el artículo publicado exige confirmar la revisión,
    # también al editar uno que ya lo estaba. Despublicar no la exige.
    will_be_published = data['is_published'] is True if 'is_published' in data else post.is_published
    if will_be_published and data.get('review_confirmed') is not True:
        return jsonify({'error': REVIEW_REQUIRED_MESSAGE}), 400

    for field in ['title', 'slug', 'content', 'featured_image_url', 'seo_keywords',
                  'references', 'category']:
        if field in data:
            value = data[field]
            setattr(post, field, sanitize_html(value) if field == 'content' else value)
    if 'is_published' in data:
        post.is_published = data['is_published'] is True
    if will_be_published:
        _mark_reviewed(post)

    db.session.commit()
    audit('post.update', post_id=post.id)
    if will_be_published:
        audit('post.publish', post_id=post.id)
    return jsonify({'data': post_schema.dump(post)})


@api_v1_bp.route('/admin/posts/<int:post_id>', methods=['DELETE'])
@admin_required
def admin_delete_post(post_id):
    from app.extensions import db
    from app.models import BlogPost

    post = db.get_or_404(BlogPost, post_id)
    db.session.delete(post)
    db.session.commit()
    audit('post.delete', post_id=post_id)
    return jsonify({'message': 'Post eliminado'}), 200


# --- Doctors CRUD ---

@api_v1_bp.route('/admin/doctors')
@admin_required
def admin_list_doctors():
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


@api_v1_bp.route('/admin/doctors', methods=['POST'])
@admin_required
def admin_create_doctor():
    from app.extensions import db
    from app.models import User, DoctorProfile

    data = request.get_json(silent=True) or {}
    required = ['name', 'username', 'password', 'specialty']
    for field in required:
        if not data.get(field):
            return jsonify({'error': f"'{field}' requerido"}), 400

    if User.query.filter_by(username=data['username']).first():
        return jsonify({'error': 'El usuario ya existe'}), 409

    user = User(
        username=data['username'],
        password_hash=generate_password_hash(data['password']),
        role='doctor'
    )
    db.session.add(user)
    db.session.flush()  # obtiene user.id sin confirmar todavía

    profile = DoctorProfile(
        user_id=user.id,
        name=data['name'],
        specialty=data['specialty'],
        color=data.get('color', '#3b82f6'),
        bio=data.get('bio', '')
    )
    db.session.add(profile)
    db.session.commit()
    audit('doctor.create', doctor_id=user.id)

    return jsonify({'data': {
        'id': user.id,
        'username': user.username,
        'name': profile.name,
        'specialty': profile.specialty
    }}), 201


@api_v1_bp.route('/admin/doctors/<int:doctor_id>', methods=['PUT'])
@admin_required
def admin_update_doctor(doctor_id):
    from app.extensions import db
    from app.models import User, DoctorProfile

    user = db.get_or_404(User, doctor_id)
    if user.role != 'doctor':
        return jsonify({'error': 'No es un médico'}), 400

    profile = DoctorProfile.query.filter_by(user_id=doctor_id).first()
    data = request.get_json(silent=True) or {}

    if data.get('username'):
        user.username = data['username']
    if data.get('password'):
        user.password_hash = generate_password_hash(data['password'])
    if profile:
        for field in ['name', 'specialty', 'bio', 'color']:
            if field in data:
                setattr(profile, field, data[field])

    db.session.commit()
    audit('doctor.update', doctor_id=doctor_id, password_changed=bool(data.get('password')))
    return jsonify({'data': doctor_schema.dump({
        'id': user.id,
        'username': user.username,
        'name': profile.name if profile else '',
        'specialty': profile.specialty if profile else ''
    })})


@api_v1_bp.route('/admin/doctors/<int:doctor_id>', methods=['DELETE'])
@admin_required
def admin_delete_doctor(doctor_id):
    from app.extensions import db
    from app.models import User, DoctorProfile, WorkSchedule, Appointment
    from app.services.booking import clinic_now
    from app.services.retention import ACTIVE_APPOINTMENT_STATUSES

    user = db.get_or_404(User, doctor_id)
    if user.role != 'doctor':
        return jsonify({'error': 'No es un médico'}), 400

    upcoming = Appointment.query.filter(
        Appointment.doctor_id == doctor_id,
        Appointment.status.in_(ACTIVE_APPOINTMENT_STATUSES),
        Appointment.start_time > clinic_now(),
    ).count()
    if upcoming:
        return jsonify({'error': f'No se puede eliminar: tiene citas futuras activas ({upcoming}). '
                                 'Avisa a los pacientes y cancélalas primero.'}), 409

    Appointment.query.filter_by(doctor_id=doctor_id).update({'doctor_id': None})
    WorkSchedule.query.filter_by(doctor_id=doctor_id).delete()
    profile = DoctorProfile.query.filter_by(user_id=doctor_id).first()
    if profile:
        db.session.delete(profile)
    db.session.delete(user)
    db.session.commit()
    audit('doctor.delete', doctor_id=doctor_id)

    return jsonify({'message': 'Médico eliminado'})


# --- Doctor work schedule ---

def _get_doctor(doctor_id):
    from app.extensions import db
    from app.models import User
    user = db.session.get(User, doctor_id)
    if not user or user.role != 'doctor':
        return None
    return user


def _schedule_payload(doctor_id):
    from app.models import WorkSchedule
    by_day = {s.day_of_week: s for s in WorkSchedule.query.filter_by(doctor_id=doctor_id)}
    days = []
    for day in range(7):
        s = by_day.get(day)
        days.append({
            'day_of_week': day,
            'is_active': bool(s and s.is_active),
            'start_time': s.start_time.strftime('%H:%M') if s else None,
            'end_time': s.end_time.strftime('%H:%M') if s else None,
        })
    return days


@api_v1_bp.route('/admin/doctors/<int:doctor_id>/schedule')
@admin_required
def admin_get_schedule(doctor_id):
    if not _get_doctor(doctor_id):
        return jsonify({'error': 'Médico no encontrado'}), 404
    return jsonify({'data': _schedule_payload(doctor_id)})


@api_v1_bp.route('/admin/doctors/<int:doctor_id>/schedule', methods=['PUT'])
@admin_required
def admin_update_schedule(doctor_id):
    """Reemplaza el horario semanal. Body: {"days": [{day_of_week, is_active, start_time, end_time}]}."""
    from app.extensions import db
    from app.models import WorkSchedule

    if not _get_doctor(doctor_id):
        return jsonify({'error': 'Médico no encontrado'}), 404

    days = (request.get_json(silent=True) or {}).get('days')
    if not isinstance(days, list):
        return jsonify({'error': "'days' debe ser una lista"}), 400

    by_day = {s.day_of_week: s for s in WorkSchedule.query.filter_by(doctor_id=doctor_id)}
    for item in days:
        day = item.get('day_of_week') if isinstance(item, dict) else None
        if not isinstance(day, int) or not 0 <= day <= 6:
            return jsonify({'error': 'day_of_week debe ser un entero entre 0 (lunes) y 6 (domingo)'}), 400

        is_active = item.get('is_active', False)
        if not isinstance(is_active, bool):
            return jsonify({'error': 'is_active debe ser true o false'}), 400

        schedule = by_day.get(day)
        if not is_active:
            if schedule:
                schedule.is_active = False
            continue

        try:
            start = datetime.strptime(item.get('start_time') or '', '%H:%M').time()
            end = datetime.strptime(item.get('end_time') or '', '%H:%M').time()
        except ValueError:
            return jsonify({'error': f'Horas inválidas para el día {day} (formato HH:MM)'}), 400
        if start >= end:
            return jsonify({'error': f'La hora de inicio debe ser anterior a la de fin (día {day})'}), 400

        if not schedule:
            schedule = WorkSchedule(doctor_id=doctor_id, day_of_week=day)
            db.session.add(schedule)
            by_day[day] = schedule
        schedule.start_time, schedule.end_time, schedule.is_active = start, end, True

    db.session.commit()
    audit('doctor.schedule', doctor_id=doctor_id)
    return jsonify({'data': _schedule_payload(doctor_id)})


# --- Services CRUD ---

def _validate_service(data):
    """Valida los campos presentes. Una duración inválida rompe el cálculo de horas libres."""
    if 'name' in data and (not isinstance(data['name'], str) or not 0 < len(data['name'].strip()) <= 100):
        return 'Nombre inválido (máximo 100 caracteres)'
    if 'duration_minutes' in data:
        duration = data['duration_minutes']
        if not isinstance(duration, int) or isinstance(duration, bool) or not 5 <= duration <= 480:
            return 'La duración debe ser un número entero entre 5 y 480 minutos'
    if 'price' in data:
        price = data['price']
        if not isinstance(price, (int, float)) or isinstance(price, bool) or not 0 <= price < 1e9:
            return 'El precio debe ser un número igual o mayor que 0'
    return None


@api_v1_bp.route('/admin/services')
@admin_required
def admin_list_services():
    from app.models import Service
    return jsonify({'data': services_schema.dump(Service.query.all())})


@api_v1_bp.route('/admin/services', methods=['POST'])
@admin_required
def admin_create_service():
    from app.extensions import db
    from app.models import Service

    data = request.get_json(silent=True) or {}
    if not data.get('name') or data.get('price') is None:
        return jsonify({'error': 'name y price requeridos'}), 400
    error = _validate_service(data)
    if error:
        return jsonify({'error': error}), 400

    service = Service(
        name=data['name'],
        duration_minutes=data.get('duration_minutes', 30),
        price=data['price']
    )
    db.session.add(service)
    db.session.commit()
    audit('service.create', service_id=service.id)
    return jsonify({'data': service_schema.dump(service)}), 201


@api_v1_bp.route('/admin/services/<int:service_id>', methods=['PUT'])
@admin_required
def admin_update_service(service_id):
    from app.extensions import db
    from app.models import Service

    service = db.get_or_404(Service, service_id)
    data = request.get_json(silent=True) or {}

    error = _validate_service(data)
    if error:
        return jsonify({'error': error}), 400

    for field in ['name', 'duration_minutes', 'price']:
        if field in data:
            setattr(service, field, data[field])

    db.session.commit()
    audit('service.update', service_id=service_id)
    return jsonify({'data': service_schema.dump(service)})


@api_v1_bp.route('/admin/services/<int:service_id>', methods=['DELETE'])
@admin_required
def admin_delete_service(service_id):
    from app.extensions import db
    from app.models import Appointment, Service

    service = db.get_or_404(Service, service_id)
    if Appointment.query.filter_by(service_id=service_id).first():
        return jsonify({'error': 'No se puede eliminar: hay citas registradas con este servicio'}), 409
    db.session.delete(service)
    db.session.commit()
    audit('service.delete', service_id=service_id)
    return jsonify({'message': 'Servicio eliminado'})


# --- Appointments Management ---

def _differs(booked, recorded):
    """Lo escrito al reservar no coincide con la ficha (ignora mayúsculas, espacios y signos)."""
    def normalize(value):
        return ''.join(ch for ch in (value or '').casefold() if ch.isalnum())
    return bool(booked) and normalize(booked) != normalize(recorded)


@api_v1_bp.route('/admin/appointments')
@admin_required
def admin_list_appointments():
    from app.models import Appointment

    doctor_id = request.args.get('doctor_id', type=int)
    status = request.args.get('status')
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)

    query = Appointment.query
    if doctor_id:
        query = query.filter_by(doctor_id=doctor_id)
    if status:
        query = query.filter_by(status=status)

    pagination = query.order_by(Appointment.start_time.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )

    result = []
    for appt in pagination.items:
        patient, guardian = appt.patient, appt.guardian
        if appt.is_minor and guardian:
            contact = {
                'contact_name': guardian.full_name,
                'contact_phone': guardian.phone,
                'contact_relationship': (guardian.relationship_detail
                                         or RELATIONSHIP_LABELS.get(guardian.relationship)),
                'guardian_accompanies': guardian.accompanies,
            }
        else:
            contact = {
                'contact_name': patient.name if patient else None,
                'contact_phone': appt.contact_phone or (patient.phone if patient else None),
                'record_phone': (patient.phone if patient and _differs(appt.contact_phone, patient.phone)
                                 else None),
                'contact_relationship': None,
                'guardian_accompanies': None,
            }
        result.append({
            'id': appt.id,
            'patient_name': patient.name if patient else 'Sin paciente',
            'booked_name': appt.booked_name if patient and _differs(appt.booked_name, patient.name) else None,
            'patient_document': patient.document_id if patient else None,
            'service_name': appt.service.name if appt.service else 'Sin servicio',
            'patient_id': appt.patient_id,
            'doctor_name': ((appt.doctor.doctor_profile.name if appt.doctor.doctor_profile
                             else appt.doctor.username) if appt.doctor else 'Sin médico'),
            'start_time': appt.start_time,
            'status': appt.status,
            'is_minor': appt.is_minor,
            **contact,
            'created_at': appt.created_at
        })

    return jsonify({
        'data': appointments_schema.dump(result),
        'pagination': {
            'page': pagination.page,
            'per_page': pagination.per_page,
            'total': pagination.total,
            'pages': pagination.pages
        }
    })


@api_v1_bp.route('/admin/appointments/<int:appt_id>', methods=['PUT'])
@admin_required
def admin_update_appointment(appt_id):
    from app.extensions import db
    from app.models import Appointment, AppointmentStatus
    from app.services.booking import check_availability, clinic_now

    appt = db.get_or_404(Appointment, appt_id)
    data = request.get_json(silent=True) or {}

    new_status = data.get('status')
    if new_status and new_status in AppointmentStatus.ALL:
        if (new_status in (AppointmentStatus.COMPLETED, AppointmentStatus.NO_SHOW)
                and appt.start_time.date() > clinic_now().date()):
            return jsonify({'error': 'La cita aún no ha ocurrido: no se puede marcar como '
                                     'completada ni como no asistida'}), 400
        # Al reactivar una cancelada, su hora pudo ocuparse con otra cita que se solapa
        reactivating = appt.status == AppointmentStatus.CANCELLED and new_status != AppointmentStatus.CANCELLED
        if reactivating and appt.doctor_id:
            duration = appt.service.duration_minutes if appt.service else 30
            if not check_availability(appt.doctor_id, appt.start_time, duration, exclude_id=appt.id):
                return jsonify({'error': 'No se puede reactivar: el médico ya tiene otra cita a esa hora'}), 409
        appt.status = new_status
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            return jsonify({'error': 'Ya existe otra cita activa del médico a esa hora'}), 409
        audit('appointment.status', appointment_id=appt.id, status=new_status)
        return jsonify({'data': {'id': appt.id, 'status': appt.status}})

    return jsonify({'error': f'Estado inválido. Opciones: {AppointmentStatus.ALL}'}), 400
