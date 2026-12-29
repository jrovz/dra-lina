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
from app.privacy import RELATIONSHIP_LABELS, STAFF_CONSENT_CHANNELS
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


# Longitudes máximas según las columnas de User y DoctorProfile
_DOCTOR_FIELDS = {'name': ('El nombre', 100), 'specialty': ('La especialidad', 100), 'username': ('El usuario', 80)}


def _clean_doctor_data(data):
    """Recorta y valida los campos de texto enviados. Devuelve el error, o None."""
    for field, (label, limit) in _DOCTOR_FIELDS.items():
        if field not in data:
            continue
        value = data[field].strip() if isinstance(data[field], str) else ''
        if not value:
            return f'{label} no puede ir en blanco'
        if len(value) > limit:
            return f'{label} admite máximo {limit} caracteres'
        data[field] = value
    if any(data.get(field) is not None and not isinstance(data[field], str) for field in ('password', 'bio', 'color')):
        return 'Datos inválidos'
    return None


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
    error = _clean_doctor_data(data)
    if error:
        return jsonify({'error': error}), 400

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

    error = _clean_doctor_data(data)
    if error:
        return jsonify({'error': error}), 400
    if data.get('username') and User.query.filter(User.username == data['username'], User.id != doctor_id).first():
        return jsonify({'error': 'El usuario ya existe'}), 409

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
        'specialty': profile.specialty if profile else '',
        'bio': profile.bio if profile else '',
        'color': profile.color if profile else ''
    })})


@api_v1_bp.route('/admin/doctors/<int:doctor_id>', methods=['DELETE'])
@admin_required
def admin_delete_doctor(doctor_id):
    from app.extensions import db
    from app.models import User, DoctorProfile, ScheduleBlock, WorkSchedule, Appointment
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
    ScheduleBlock.query.filter_by(doctor_id=doctor_id).delete()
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


def _schedule_payload(doctor):
    from app.models import WorkSchedule
    rows = WorkSchedule.query.filter_by(doctor_id=doctor.id).order_by(WorkSchedule.start_time).all()
    days = []
    for day in range(7):
        ranges = [r for r in rows if r.day_of_week == day]
        active = [r for r in ranges if r.is_active]
        days.append({
            'day_of_week': day,
            'is_active': bool(active),
            # En un día sin atención se devuelven las horas que tenía, por si se reactiva
            'ranges': [{'start_time': r.start_time.strftime('%H:%M'), 'end_time': r.end_time.strftime('%H:%M')}
                       for r in (active or ranges)],
        })
    profile = doctor.doctor_profile
    return {'days': days, 'works_holidays': bool(profile and profile.works_holidays)}


@api_v1_bp.route('/admin/doctors/<int:doctor_id>/schedule')
@admin_required
def admin_get_schedule(doctor_id):
    doctor = _get_doctor(doctor_id)
    if not doctor:
        return jsonify({'error': 'Médico no encontrado'}), 404
    return jsonify({'data': _schedule_payload(doctor)})


MAX_RANGES_PER_DAY = 6


def _parse_ranges(ranges, day):
    """Franjas de un día ordenadas y sin solapes. Devuelve (franjas, error)."""
    if not isinstance(ranges, list) or not 0 < len(ranges) <= MAX_RANGES_PER_DAY:
        return None, f'Indica entre 1 y {MAX_RANGES_PER_DAY} franjas para el día {day}'
    parsed = []
    for item in ranges:
        try:
            start = datetime.strptime(item['start_time'], '%H:%M').time()
            end = datetime.strptime(item['end_time'], '%H:%M').time()
        except (KeyError, TypeError, ValueError):
            return None, f'Horas inválidas para el día {day} (formato HH:MM)'
        if start >= end:
            return None, f'La hora de inicio debe ser anterior a la de fin (día {day})'
        parsed.append((start, end))
    parsed.sort()
    if any(following[0] < previous[1] for previous, following in zip(parsed, parsed[1:])):
        return None, f'Las franjas del día {day} se solapan'
    return parsed, None


@api_v1_bp.route('/admin/doctors/<int:doctor_id>/schedule', methods=['PUT'])
@admin_required
def admin_update_schedule(doctor_id):
    """Reemplaza las franjas de los días enviados.

    Body: {"days": [{day_of_week, is_active, ranges: [{start_time, end_time}]}], "works_holidays": bool}.
    Un día inactivo conserva sus horas guardadas.
    """
    from app.extensions import db
    from app.models import WorkSchedule

    doctor = _get_doctor(doctor_id)
    if not doctor:
        return jsonify({'error': 'Médico no encontrado'}), 404

    data = request.get_json(silent=True)
    days = data.get('days') if isinstance(data, dict) else None
    if not isinstance(days, list):
        return jsonify({'error': "'days' debe ser una lista"}), 400
    works_holidays = data.get('works_holidays')
    if works_holidays is not None and not isinstance(works_holidays, bool):
        return jsonify({'error': 'works_holidays debe ser true o false'}), 400

    # Se valida todo antes de tocar la base
    changes = {}
    for item in days:
        day = item.get('day_of_week') if isinstance(item, dict) else None
        if not isinstance(day, int) or isinstance(day, bool) or not 0 <= day <= 6:
            return jsonify({'error': 'day_of_week debe ser un entero entre 0 (lunes) y 6 (domingo)'}), 400
        is_active = item.get('is_active', False)
        if not isinstance(is_active, bool):
            return jsonify({'error': 'is_active debe ser true o false'}), 400
        ranges = None
        if is_active:
            ranges, error = _parse_ranges(item.get('ranges'), day)
            if error:
                return jsonify({'error': error}), 400
        changes[day] = ranges

    for day, ranges in changes.items():
        rows = WorkSchedule.query.filter_by(doctor_id=doctor_id, day_of_week=day)
        if ranges is None:
            rows.update({'is_active': False})
            continue
        rows.delete()
        db.session.add_all([WorkSchedule(doctor_id=doctor_id, day_of_week=day, start_time=start,
                                         end_time=end, is_active=True) for start, end in ranges])
    if works_holidays is not None and doctor.doctor_profile:
        doctor.doctor_profile.works_holidays = works_holidays

    db.session.commit()
    audit('doctor.schedule', doctor_id=doctor_id)
    return jsonify({'data': _schedule_payload(doctor)})


# --- Días sin atención ---

def _block_dict(block):
    from app.models import Appointment
    from app.services.retention import ACTIVE_APPOINTMENT_STATUSES

    # Bloquear no mueve ni cancela las citas que ya había: el panel avisa de cuántas quedan
    affected = Appointment.query.filter(
        Appointment.status.in_(ACTIVE_APPOINTMENT_STATUSES),
        Appointment.start_time >= datetime.combine(block.start_date, datetime.min.time()),
        Appointment.start_time <= datetime.combine(block.end_date, datetime.max.time()),
    )
    if block.doctor_id:
        affected = affected.filter(Appointment.doctor_id == block.doctor_id)
    profile = block.doctor.doctor_profile if block.doctor else None
    return {
        'id': block.id,
        'doctor_id': block.doctor_id,
        'doctor_name': (profile.name if profile else block.doctor.username) if block.doctor else None,
        'start_date': block.start_date.isoformat(),
        'end_date': block.end_date.isoformat(),
        'reason': block.reason,
        'active_appointments': affected.count(),
    }


@api_v1_bp.route('/admin/schedule-blocks')
@admin_required
def admin_list_blocks():
    """Bloqueos vigentes y futuros."""
    from app.models import ScheduleBlock
    from app.services.booking import clinic_now

    blocks = (ScheduleBlock.query.filter(ScheduleBlock.end_date >= clinic_now().date())
              .order_by(ScheduleBlock.start_date, ScheduleBlock.id).all())
    return jsonify({'data': [_block_dict(b) for b in blocks]})


@api_v1_bp.route('/admin/schedule-blocks', methods=['POST'])
@admin_required
def admin_create_block():
    """Body: {start_date, end_date, doctor_id?, reason?}. Sin doctor_id cierra todo el consultorio."""
    from app.extensions import db
    from app.models import ScheduleBlock
    from app.services.booking import clinic_now

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Se esperaba un objeto JSON'}), 400
    try:
        start = datetime.strptime(data.get('start_date'), '%Y-%m-%d').date()
        end = datetime.strptime(data.get('end_date'), '%Y-%m-%d').date()
    except (TypeError, ValueError):
        return jsonify({'error': 'Fechas inválidas (formato AAAA-MM-DD)'}), 400
    if end < start:
        return jsonify({'error': 'La fecha final no puede ser anterior a la inicial'}), 400
    if end < clinic_now().date():
        return jsonify({'error': 'Esas fechas ya pasaron'}), 400
    if (end - start).days > 366:
        return jsonify({'error': 'Un bloqueo no puede durar más de un año'}), 400
    doctor_id = data.get('doctor_id')
    if doctor_id is not None and (not isinstance(doctor_id, int) or not _get_doctor(doctor_id)):
        return jsonify({'error': 'Médico no encontrado'}), 404
    reason = data.get('reason') or ''
    if not isinstance(reason, str) or len(reason.strip()) > 100:
        return jsonify({'error': 'Motivo inválido (máximo 100 caracteres)'}), 400

    block = ScheduleBlock(doctor_id=doctor_id, start_date=start, end_date=end, reason=reason.strip() or None)
    db.session.add(block)
    db.session.commit()
    audit('schedule.block', block_id=block.id, doctor_id=doctor_id)
    return jsonify({'data': _block_dict(block)}), 201


@api_v1_bp.route('/admin/schedule-blocks/<int:block_id>', methods=['DELETE'])
@admin_required
def admin_delete_block(block_id):
    from app.extensions import db
    from app.models import ScheduleBlock

    db.session.delete(db.get_or_404(ScheduleBlock, block_id))
    db.session.commit()
    audit('schedule.unblock', block_id=block_id)
    return jsonify({'message': 'Bloqueo eliminado'})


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
    from app.services import sicme

    doctor_id = request.args.get('doctor_id', type=int)
    status = request.args.get('status')
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)

    query = Appointment.query
    if doctor_id:
        query = query.filter_by(doctor_id=doctor_id)
    if status:
        query = query.filter_by(status=status)
    order = Appointment.start_time.desc()
    if request.args.get('sicme') == 'pendientes':
        query = query.filter(sicme.pending_filter())
        order = Appointment.start_time.asc()  # primero lo más urgente

    pagination = query.order_by(order, Appointment.id).paginate(
        page=page, per_page=per_page, error_out=False
    )

    result = []
    for appt in pagination.items:
        patient, guardian = appt.patient, appt.guardian
        if appt.is_minor and guardian:
            contact = {
                'contact_name': guardian.full_name,
                'contact_phone': guardian.phone,
                'contact_email': guardian.email,
                'contact_document': f'{guardian.document_type} {guardian.document_number}',
                'contact_relationship': (guardian.relationship_detail
                                         or RELATIONSHIP_LABELS.get(guardian.relationship)),
                'guardian_accompanies': guardian.accompanies,
            }
        else:
            contact = {
                'contact_name': patient.name if patient else None,
                'contact_phone': appt.contact_phone or (patient.phone if patient else None),
                'contact_email': appt.contact_email or (patient.email if patient else None),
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
            'doctor_id': appt.doctor_id,
            'doctor_name': ((appt.doctor.doctor_profile.name if appt.doctor.doctor_profile
                             else appt.doctor.username) if appt.doctor else 'Sin médico'),
            'start_time': appt.start_time,
            'status': appt.status,
            'is_minor': appt.is_minor,
            'sicme_action': sicme.pending_action(appt),
            'sicme_start_time': appt.sicme_start_time,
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


@api_v1_bp.route('/admin/doctors/<int:doctor_id>/slots')
@admin_required
def admin_doctor_slots(doctor_id):
    """Horas libres para una cita nueva, sin la antelación máxima de la web. Query: date y service_id."""
    from app.extensions import db
    from app.models import Service
    from app.services.booking import closed_reason, get_available_slots

    if not _get_doctor(doctor_id):
        return jsonify({'error': 'Médico no encontrado'}), 404
    service = db.session.get(Service, request.args.get('service_id', 0, type=int))
    if not service:
        return jsonify({'error': 'Servicio no encontrado'}), 404
    try:
        day = datetime.strptime(request.args.get('date') or '', '%Y-%m-%d').date()
    except ValueError:
        return jsonify({'error': 'Formato de fecha inválido (AAAA-MM-DD)'}), 400
    closed = closed_reason(doctor_id, day)
    return jsonify({'data': get_available_slots(doctor_id, day, service.duration_minutes),
                    'closed': closed[0] if closed else None,
                    'closed_detail': closed[1] if closed else None})


@api_v1_bp.route('/admin/appointments', methods=['POST'])
@admin_required
def admin_create_appointment():
    """Registra una cita pedida por teléfono o en el consultorio, o una que ya estaba en SICME.

    Mismo cuerpo que la reserva pública, sin sus límites de cantidad ni de antelación, más:
    - consent.channel: 'telefono' o 'presencial'. Queda anotado quién registró la autorización.
    - from_sicme: true si ya existía allá. Se guarda sin autorización (aquí nadie la otorgó) y se
      admite fuera del horario de la web: si se rechazara, esa hora seguiría saliendo libre.
    """
    from app.models import AppointmentStatus
    from app.services.booking import check_availability, clinic_now, get_available_slots
    from app.services.new_appointment import parse_booking, save_booking

    data = request.get_json(silent=True)
    from_sicme = isinstance(data, dict) and data.get('from_sicme') is True
    booking, error = parse_booking(data, from_sicme=from_sicme)
    if error:
        return jsonify({'error': error[0]}), error[1]
    if not from_sicme and data['consent'].get('channel') not in STAFF_CONSENT_CHANNELS:
        return jsonify({'error': 'Indica si la autorización se dio por teléfono o en el consultorio'}), 400
    if not _get_doctor(booking.doctor_id):
        return jsonify({'error': 'Médico no encontrado'}), 404
    start, duration = booking.start_time, booking.service.duration_minutes
    if start <= clinic_now():
        return jsonify({'error': 'La cita debe ser en una fecha y hora futuras'}), 400
    if from_sicme:
        if not check_availability(booking.doctor_id, start, duration):
            return jsonify({'error': 'El médico ya tiene en la web otra cita que se cruza con esa hora. '
                                     'Revisa si es la misma.'}), 409
        extra = {'sicme_start_time': start, 'sicme_doctor_id': booking.doctor_id}
        consent = None
    else:
        if start.strftime('%H:%M') not in get_available_slots(booking.doctor_id, start.date(), duration):
            return jsonify({'error': 'Esa hora no está disponible'}), 409
        extra = {}
        # Sin IP ni navegador: serían los del consultorio, no los de quien autorizó
        consent = {'channel': data['consent']['channel'], 'recorded_by_id': int(get_jwt_identity())}

    # Ya se acordó con el paciente: no queda pendiente de confirmar
    appt = save_booking(booking, consent=consent, status=AppointmentStatus.CONFIRMED, **extra)
    if appt is None:
        return jsonify({'error': 'Esa hora no está disponible'}), 409
    audit('appointment.create', appointment_id=appt.id, from_sicme=from_sicme)
    return jsonify({'data': {'id': appt.id, 'status': appt.status,
                             'start_time': appt.start_time.strftime('%Y-%m-%dT%H:%M:%S')}}), 201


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


@api_v1_bp.route('/admin/appointments/<int:appt_id>/sicme', methods=['POST'])
@admin_required
def admin_mark_sicme(appt_id):
    """Anota que SICME ya refleja la cita. Body: lo que se veía en pantalla, {start_time, doctor_id, status}.

    Si la cita cambió mientras tanto responde 409: en SICME quedaría la hora anterior.
    Con {undo: true} vuelve a quedar como no registrada.
    """
    from app.extensions import db
    from app.models import Appointment
    from app.services import sicme

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Se esperaba un objeto JSON'}), 400
    # Bloquea la fila: que nadie la mueva entre la comparación y el guardado
    appt = db.first_or_404(db.select(Appointment).filter_by(id=appt_id).with_for_update())
    if data.get('undo') is True:
        sicme.clear(appt)
    else:
        seen = (data.get('start_time'), data.get('doctor_id'), data.get('status'))
        if seen != (appt.start_time.strftime('%Y-%m-%dT%H:%M:%S'), appt.doctor_id, appt.status):
            db.session.rollback()
            return jsonify({'error': 'La cita cambió mientras la pasabas a SICME. Revisa los datos nuevos.'}), 409
        sicme.mark_synced(appt)
    db.session.commit()
    audit('appointment.sicme', appointment_id=appt.id, undo=data.get('undo') is True)
    return jsonify({'data': {'id': appt.id, 'sicme_action': sicme.pending_action(appt)}})


def _reschedule_target(appt, doctor_id):
    """Comprueba que la cita se puede mover y con qué médico. Devuelve (doctor_id, error, status)."""
    from app.services.retention import ACTIVE_APPOINTMENT_STATUSES

    if appt.status not in ACTIVE_APPOINTMENT_STATUSES:
        return None, 'Solo se pueden reprogramar citas pendientes o confirmadas', 409
    if doctor_id is None:
        doctor_id = appt.doctor_id
    if doctor_id is None:
        return None, 'Elige un médico', 400
    if not isinstance(doctor_id, int) or not _get_doctor(doctor_id):
        return None, 'Médico no encontrado', 404
    return doctor_id, None, None


@api_v1_bp.route('/admin/appointments/<int:appt_id>/slots')
@admin_required
def admin_reschedule_slots(appt_id):
    """Horas a las que se puede mover la cita. Query: date y, para cambiar de médico, doctor_id."""
    from app.extensions import db
    from app.models import Appointment
    from app.services.booking import closed_reason, get_available_slots

    appt = db.get_or_404(Appointment, appt_id)
    doctor_id, error, status = _reschedule_target(appt, request.args.get('doctor_id', type=int))
    if error:
        return jsonify({'error': error}), status
    try:
        day = datetime.strptime(request.args.get('date') or '', '%Y-%m-%d').date()
    except ValueError:
        return jsonify({'error': 'Formato de fecha inválido (AAAA-MM-DD)'}), 400

    slots = get_available_slots(doctor_id, day, appt.service.duration_minutes, exclude_id=appt.id)
    if doctor_id == appt.doctor_id and day == appt.start_time.date():
        current = appt.start_time.strftime('%H:%M')
        slots = [s for s in slots if s != current]  # su hora actual no es un cambio
    closed = closed_reason(doctor_id, day)
    return jsonify({'data': slots, 'closed': closed[0] if closed else None,
                    'closed_detail': closed[1] if closed else None})


@api_v1_bp.route('/admin/appointments/<int:appt_id>/reschedule', methods=['POST'])
@admin_required
def admin_reschedule_appointment(appt_id):
    """Mueve la cita a otra hora libre. Body: {date, time, doctor_id?}.

    Conserva el estado, el servicio y las autorizaciones. No aplica la antelación máxima
    de la reserva en línea.
    """
    from app.extensions import db
    from app.models import Appointment
    from app.services.booking import get_available_slots

    appt = db.get_or_404(Appointment, appt_id)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Se esperaba un objeto JSON'}), 400
    doctor_id, error, status = _reschedule_target(appt, data.get('doctor_id'))
    if error:
        return jsonify({'error': error}), status
    try:
        start = datetime.strptime(f"{data.get('date')}T{data.get('time')}", '%Y-%m-%dT%H:%M')
    except ValueError:
        return jsonify({'error': 'Fecha u hora inválidas'}), 400
    if doctor_id == appt.doctor_id and start == appt.start_time:
        return jsonify({'error': 'La cita ya está a esa hora'}), 400
    slots = get_available_slots(doctor_id, start.date(), appt.service.duration_minutes, exclude_id=appt.id)
    if start.strftime('%H:%M') not in slots:
        return jsonify({'error': 'Esa hora no está disponible'}), 409

    previous = appt.start_time
    appt.start_time, appt.doctor_id = start, doctor_id
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({'error': 'Esa hora no está disponible'}), 409
    audit('appointment.reschedule', appointment_id=appt.id, doctor_id=doctor_id,
          previous=previous.isoformat(), new=start.isoformat())
    return jsonify({'data': {'id': appt.id, 'start_time': start.strftime('%Y-%m-%dT%H:%M:%S'),
                             'doctor_id': doctor_id, 'status': appt.status}})
