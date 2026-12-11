"""
Gestión de pacientes en el panel (fase D del plan de habeas data, Ley 1581):
consultar, rectificar, exportar, revocar la autorización y suprimir los datos
de un titular. Todo exige rol admin y queda en el log de auditoría (solo ids).
"""
from datetime import datetime, timezone

from flask import jsonify, request
from sqlalchemy import func, or_

from . import api_v1_bp
from app import privacy
from app.extensions import db
from app.security import admin_required, audit

ANON_PATIENT_NAME = 'Paciente suprimido'
ANON_GUARDIAN_NAME = 'Responsable suprimido'
_ACTIVE_STATUSES = ('pendiente_confirmacion', 'confirmada')


def _now():
    return datetime.now(timezone.utc)


def _iso(value):
    """Hora local de la clínica (así se guardan las citas), sin zona."""
    return value.strftime('%Y-%m-%dT%H:%M:%S') if value else None


def _iso_utc(value):
    """Marcas de tiempo guardadas en UTC: se envían con 'Z' para que el navegador las convierta."""
    return value.strftime('%Y-%m-%dT%H:%M:%SZ') if value else None


def _doctor_name(user):
    if not user:
        return None
    return user.doctor_profile.name if user.doctor_profile else user.username


def _guardian_dict(g):
    return {
        'id': g.id,
        'full_name': g.full_name,
        'document_type': g.document_type,
        'document_number': g.document_number,
        'relationship': g.relationship,
        'relationship_label': g.relationship_detail or privacy.RELATIONSHIP_LABELS.get(g.relationship),
        'relationship_detail': g.relationship_detail,
        'phone': g.phone or None,
        'email': g.email,
        'accompanies': g.accompanies,
    }


def _patient_dict(p):
    return {
        'id': p.id,
        'name': p.name,
        'document_id': p.document_id,
        'phone': p.phone,
        'email': p.email,
        'age': p.age,
        'created_at': _iso_utc(p.created_at),
        'updated_at': _iso_utc(p.updated_at),
        'anonymized_at': _iso_utc(p.anonymized_at),
    }


def _patient_file(p):
    """Todo lo que el sistema guarda de un titular (ficha y exportación)."""
    from app.models import Appointment
    appointments = (Appointment.query.filter_by(patient_id=p.id)
                    .order_by(Appointment.start_time.desc()).all())
    consents = sorted(p.consents, key=lambda c: c.granted_at or datetime.min, reverse=True)
    return {
        'patient': _patient_dict(p),
        'appointments': [{
            'id': a.id,
            'start_time': _iso(a.start_time),
            'service_name': a.service.name if a.service else None,
            'doctor_name': _doctor_name(a.doctor),
            'status': a.status,
            'is_minor': a.is_minor,
            'guardian': _guardian_dict(a.guardian) if a.guardian else None,
            'created_at': _iso_utc(a.created_at),
        } for a in appointments],
        'consents': [{
            'id': c.id,
            'appointment_id': c.appointment_id,
            'policy_version': c.policy_version,
            'scope_general': c.scope_general,
            'scope_sensitive': c.scope_sensitive,
            'scope_reminders': c.scope_reminders,
            'granted_by': c.granted_by,
            'guardian_name': c.guardian.full_name if c.guardian else None,
            'granted_at': _iso_utc(c.granted_at),
            'revoked_at': _iso_utc(c.revoked_at),
        } for c in consents],
        'data_requests': [{
            'id': r.id,
            'radicado': r.radicado,
            'type': r.type,
            'type_label': privacy.REQUEST_TYPES.get(r.type, {}).get('label', r.type),
            'status': r.status,
            'status_label': privacy.REQUEST_STATUSES.get(r.status, r.status),
            'received_at': _iso_utc(r.received_at),
            'responded_at': _iso_utc(r.responded_at),
        } for r in sorted(p.data_requests, key=lambda r: r.id, reverse=True)],
    }


def _get_patient(patient_id):
    from app.models import Patient
    return db.get_or_404(Patient, patient_id)


@api_v1_bp.route('/admin/patients')
@admin_required
def admin_list_patients():
    from app.models import Appointment, ConsentRecord, LegalGuardian, Patient

    q = (request.args.get('q') or '').strip()
    page = max(request.args.get('page', 1, type=int), 1)
    per_page = min(max(request.args.get('per_page', 20, type=int), 1), 100)

    query = Patient.query
    if q:
        like = f'%{q[:100]}%'
        # También por el responsable legal: él también puede ejercer sus derechos
        guardian_match = (db.session.query(Appointment.patient_id)
                          .join(LegalGuardian, LegalGuardian.appointment_id == Appointment.id)
                          .filter(or_(LegalGuardian.full_name.ilike(like),
                                      LegalGuardian.document_number.ilike(like))))
        query = query.filter(or_(Patient.name.ilike(like), Patient.document_id.ilike(like),
                                 Patient.phone.ilike(like), Patient.id.in_(guardian_match)))
    pagination = query.order_by(Patient.id.desc()).paginate(page=page, per_page=per_page, error_out=False)

    ids = [p.id for p in pagination.items]
    stats = {}
    if ids:
        for pid, count, last, minors in (db.session.query(
                Appointment.patient_id, func.count(Appointment.id), func.max(Appointment.start_time),
                func.sum(db.case((Appointment.is_minor.is_(True), 1), else_=0)))
                .filter(Appointment.patient_id.in_(ids)).group_by(Appointment.patient_id)):
            stats[pid] = (count, last, bool(minors))
    active_consent = {pid for (pid,) in db.session.query(ConsentRecord.patient_id).filter(
        ConsentRecord.patient_id.in_(ids), ConsentRecord.revoked_at.is_(None)).distinct()} if ids else set()

    data = []
    for p in pagination.items:
        count, last, minors = stats.get(p.id, (0, None, False))
        data.append({**_patient_dict(p), 'appointments_count': count, 'last_appointment': _iso(last),
                     'has_minor_appointments': minors, 'consent_active': p.id in active_consent})
    return jsonify({'data': data, 'pagination': {
        'page': pagination.page, 'per_page': pagination.per_page,
        'total': pagination.total, 'pages': pagination.pages}})


@api_v1_bp.route('/admin/patients/<int:patient_id>')
@admin_required
def admin_get_patient(patient_id):
    patient = _get_patient(patient_id)
    audit('patient.view', patient_id=patient.id)
    return jsonify({'data': _patient_file(patient)})


@api_v1_bp.route('/admin/patients/<int:patient_id>', methods=['PUT'])
@admin_required
def admin_update_patient(patient_id):
    """Actualización y rectificación de los datos del titular."""
    from app.models import Patient

    patient = _get_patient(patient_id)
    if patient.anonymized_at:
        return jsonify({'error': 'Los datos de este paciente fueron suprimidos'}), 409
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Se esperaba un objeto JSON'}), 400

    changes = {}
    if 'name' in data:
        if not isinstance(data['name'], str) or not data['name'].strip() or len(data['name'].strip()) > 100:
            return jsonify({'error': 'Nombre inválido (máximo 100 caracteres)'}), 400
        changes['name'] = data['name'].strip()
    if 'document_id' in data:
        doc = data['document_id']
        if not isinstance(doc, str) or not doc.strip() or len(doc.strip()) > 30:
            return jsonify({'error': 'Documento inválido (máximo 30 caracteres)'}), 400
        doc = doc.strip()
        other = Patient.query.filter(Patient.document_id == doc, Patient.id != patient.id).first()
        if other:
            return jsonify({'error': 'Ya existe otro paciente con ese documento'}), 409
        changes['document_id'] = doc
    if 'phone' in data:
        phone = (data['phone'] or '').strip() if isinstance(data['phone'], (str, type(None))) else None
        if phone is None or (phone and not privacy.PHONE_RE.match(phone)):
            return jsonify({'error': 'Celular inválido'}), 400
        changes['phone'] = phone or None
    if 'email' in data:
        email = (data['email'] or '').strip() if isinstance(data['email'], (str, type(None))) else None
        if email is None or (email and (len(email) > 120 or not privacy.EMAIL_RE.match(email))):
            return jsonify({'error': 'Correo inválido'}), 400
        changes['email'] = email or None
    if 'age' in data:
        age = data['age']
        if not isinstance(age, int) or isinstance(age, bool) or not 0 <= age <= 120:
            return jsonify({'error': 'Edad inválida (0 a 120)'}), 400
        changes['age'] = age
    if not changes:
        return jsonify({'error': 'No hay cambios'}), 400

    # Un adulto necesita un celular de contacto; un menor puede no tenerlo (contacta su responsable)
    is_adult = changes.get('age', patient.age) >= privacy.ADULT_AGE
    if is_adult and not changes.get('phone', patient.phone):
        return jsonify({'error': 'Un paciente mayor de edad necesita un celular de contacto'}), 400

    for field, value in changes.items():
        setattr(patient, field, value)
    db.session.commit()
    audit('patient.rectify', patient_id=patient.id, fields=','.join(sorted(changes)))
    return jsonify({'data': _patient_file(patient)})


@api_v1_bp.route('/admin/guardians/<int:guardian_id>', methods=['PUT'])
@admin_required
def admin_update_guardian(guardian_id):
    """Rectificación de los datos de un responsable legal (también es titular)."""
    from app.models import LegalGuardian

    guardian = db.get_or_404(LegalGuardian, guardian_id)
    patient = guardian.appointment.patient
    if patient.anonymized_at:
        return jsonify({'error': 'Los datos de este paciente fueron suprimidos'}), 409
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Se esperaba un objeto JSON'}), 400

    fields = ('full_name', 'document_type', 'document_number', 'relationship',
              'relationship_detail', 'phone', 'email')
    merged = {f: data[f] if f in data else getattr(guardian, f) for f in fields}
    merged['accompanies'] = True
    cleaned, error = privacy.validate_guardian(merged, patient.document_id)
    if error:
        return jsonify({'error': error}), 400
    changed = sorted(f for f in fields if getattr(guardian, f) != cleaned[f])
    for f in fields:
        setattr(guardian, f, cleaned[f])
    db.session.commit()
    audit('guardian.rectify', guardian_id=guardian.id, patient_id=patient.id, fields=','.join(changed))
    return jsonify({'data': _patient_file(patient)})


@api_v1_bp.route('/admin/patients/<int:patient_id>/export')
@admin_required
def admin_export_patient(patient_id):
    """Todos los datos del titular, para responder una consulta (Ley 1581 art. 14)."""
    patient = _get_patient(patient_id)
    payload = {
        'exported_at': _iso_utc(_now()),
        'policy_version': privacy.policy_version(),
        'note': ('Datos personales que el consultorio de la Dra. Lina María Valencia Arias '
                 'conserva sobre el titular y, si aplica, sobre sus responsables legales.'),
        **_patient_file(patient),
    }
    audit('patient.export', patient_id=patient.id)
    response = jsonify(payload)
    response.headers['Content-Disposition'] = f'attachment; filename=datos-paciente-{patient.id}.json'
    response.headers['Cache-Control'] = 'no-store'
    return response


@api_v1_bp.route('/admin/patients/<int:patient_id>/revoke-consent', methods=['POST'])
@admin_required
def admin_revoke_consent(patient_id):
    """Revocatoria de la autorización: se marca, nunca se borra la prueba."""
    patient = _get_patient(patient_id)
    now = _now()
    revoked = 0
    for consent in patient.consents:
        if consent.revoked_at is None:
            consent.revoked_at = now
            revoked += 1
    db.session.commit()
    audit('patient.revoke_consent', patient_id=patient.id, revoked=revoked)
    return jsonify({'data': {'revoked': revoked, **_patient_file(patient)}})


@api_v1_bp.route('/admin/patients/<int:patient_id>/anonymize', methods=['POST'])
@admin_required
def admin_anonymize_patient(patient_id):
    """Supresión: reemplaza los datos identificativos del paciente y de sus responsables.

    Se conservan, sin identificar, las citas (estadística) y la constancia de que hubo
    una autorización y se revocó. Las citas futuras activas se cancelan.
    Requiere confirmar escribiendo el documento actual del paciente.
    """
    from app.models import Appointment
    from app.services.booking import clinic_now

    patient = _get_patient(patient_id)
    if patient.anonymized_at:
        return jsonify({'error': 'Los datos de este paciente ya fueron suprimidos'}), 409
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict) or (data.get('confirm') or '').strip() != patient.document_id:
        return jsonify({'error': 'Para confirmar, escribe el documento del paciente'}), 400

    now = _now()
    clinic_today = clinic_now()  # las citas se guardan en hora local de la clínica
    cancelled = 0
    for appt in Appointment.query.filter_by(patient_id=patient.id).all():
        if appt.status in _ACTIVE_STATUSES and appt.start_time >= clinic_today:
            appt.status = 'cancelada'
            cancelled += 1
        if appt.guardian:
            g = appt.guardian
            g.full_name = ANON_GUARDIAN_NAME
            g.document_number = f'SUPRIMIDO-{g.id}'
            g.phone = ''
            g.email = None
            g.relationship_detail = None
    for consent in patient.consents:
        if consent.revoked_at is None:
            consent.revoked_at = now
        consent.ip_hash = None
        consent.user_agent = None

    patient.name = ANON_PATIENT_NAME
    patient.document_id = f'SUPRIMIDO-{patient.id}'
    patient.phone = None
    patient.email = None
    patient.anonymized_at = now
    db.session.commit()
    audit('patient.anonymize', patient_id=patient.id, cancelled=cancelled)
    return jsonify({'data': {'cancelled_appointments': cancelled, **_patient_file(patient)}})
