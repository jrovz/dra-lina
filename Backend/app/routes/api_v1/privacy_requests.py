"""
Canal de derechos del titular (fase C del plan de habeas data, Ley 1581 arts. 14 y 15).

- Público: radicar una solicitud. Nunca devuelve datos personales: el consultorio
  verifica la identidad y responde por el medio indicado.
- Panel (admin): bandeja con la fecha límite en días hábiles, trámite, prórroga
  y cierre. Cada acción queda en el log de auditoría (solo ids).
"""
from datetime import datetime, timezone

from flask import jsonify, request
from sqlalchemy import or_

from . import api_v1_bp
from app import privacy
from app.extensions import db, limiter
from app.security import admin_required, audit
from app.services.booking import clinic_now
from app.services.business_days import add_business_days, business_days_left

_CHANNELS = ('email', 'phone')
_ACTING_AS = ('titular', 'representante')


def _iso_utc(value):
    return value.strftime('%Y-%m-%dT%H:%M:%SZ') if value else None


def _clean(value, limit):
    if not isinstance(value, str):
        return None
    value = value.strip()
    return value if value and len(value) <= limit else None


def request_kind(req_type):
    return privacy.REQUEST_TYPES[req_type]['kind']


def _request_dict(r, today=None):
    today = today or clinic_now().date()
    is_open = r.status in privacy.REQUEST_OPEN_STATUSES
    days_left = business_days_left(today, r.due_date) if is_open else None
    return {
        'id': r.id,
        'radicado': r.radicado,
        'type': r.type,
        'type_label': privacy.REQUEST_TYPES.get(r.type, {}).get('label', r.type),
        'kind': privacy.REQUEST_TYPES.get(r.type, {}).get('kind'),
        'status': r.status,
        'status_label': privacy.REQUEST_STATUSES.get(r.status, r.status),
        'requester_name': r.requester_name,
        'requester_document': r.requester_document,
        'acting_as': r.acting_as,
        'on_behalf_of': r.on_behalf_of,
        'contact_channel': r.contact_channel,
        'contact_value': r.contact_value,
        'description': r.description,
        'policy_version': r.policy_version,
        'patient': {'id': r.patient.id, 'name': r.patient.name} if r.patient else None,
        'received_at': _iso_utc(r.received_at),
        'due_date': r.due_date.isoformat(),
        'days_left': days_left,
        'overdue': is_open and days_left < 0,
        'extended_at': _iso_utc(r.extended_at),
        'extension_reason': r.extension_reason,
        'can_extend': is_open and r.extended_at is None and days_left >= 0,
        'responded_at': _iso_utc(r.responded_at),
        'response_summary': r.response_summary,
    }


# --- Público ---

@api_v1_bp.route('/privacy/requests/options')
def privacy_request_options():
    return jsonify({'data': {
        'policy_version': privacy.policy_version(),
        'types': [{'value': k, 'label': v['label'], 'kind': v['kind'],
                   'business_days': privacy.REQUEST_DEADLINES[v['kind']],
                   'needs_description': k in privacy.REQUEST_TYPES_NEED_DESCRIPTION}
                  for k, v in privacy.REQUEST_TYPES.items()],
    }})


@api_v1_bp.route('/privacy/requests', methods=['POST'])
@limiter.limit('5/hour')
def create_privacy_request():
    from app.models import DataRequest

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Se esperaba un objeto JSON'}), 400

    req_type = data.get('type')
    if req_type not in privacy.REQUEST_TYPES:
        return jsonify({'error': 'Elige qué quieres solicitar'}), 400
    name = _clean(data.get('requester_name'), 100)
    if not name or len(name) < 3:
        return jsonify({'error': 'Escribe tu nombre completo'}), 400
    document = _clean(data.get('requester_document'), 30)
    if not document or not privacy.DOCUMENT_RE.match(document):
        return jsonify({'error': 'Número de documento inválido'}), 400
    acting_as = data.get('acting_as', 'titular')
    if acting_as not in _ACTING_AS:
        return jsonify({'error': 'Indica si la solicitud es tuya o de alguien que representas'}), 400
    on_behalf_of = None
    if acting_as == 'representante':
        on_behalf_of = _clean(data.get('on_behalf_of'), 100)
        if not on_behalf_of or len(on_behalf_of) < 3:
            return jsonify({'error': 'Escribe el nombre de la persona que representas'}), 400
    channel = data.get('contact_channel')
    if channel not in _CHANNELS:
        return jsonify({'error': 'Elige cómo quieres recibir la respuesta'}), 400
    contact = _clean(data.get('contact_value'), 120)
    pattern = privacy.EMAIL_RE if channel == 'email' else privacy.PHONE_RE
    if not contact or not pattern.match(contact):
        return jsonify({'error': 'Correo inválido' if channel == 'email' else 'Celular inválido'}), 400
    description = data.get('description')
    if description is not None and not isinstance(description, str):
        return jsonify({'error': 'Descripción inválida'}), 400
    description = (description or '').strip() or None
    if description and len(description) > 2000:
        return jsonify({'error': 'La descripción admite máximo 2000 caracteres'}), 400
    if req_type in privacy.REQUEST_TYPES_NEED_DESCRIPTION and (not description or len(description) < 10):
        return jsonify({'error': 'Cuéntanos qué datos hay que corregir o cuál es tu queja'}), 400
    if data.get('accept_policy') is not True:
        return jsonify({'error': 'Debes aceptar la política de tratamiento de datos'}), 400

    received = clinic_now().date()
    deadline = privacy.REQUEST_DEADLINES[request_kind(req_type)]
    item = DataRequest(
        type=req_type, requester_name=name, requester_document=document,
        acting_as=acting_as, on_behalf_of=on_behalf_of,
        contact_channel=channel, contact_value=contact, description=description,
        policy_version=privacy.policy_version(), ip_hash=privacy.ip_hash(),
        due_date=add_business_days(received, deadline),
    )
    db.session.add(item)
    db.session.flush()
    item.radicado = f'HD-{received.year}-{item.id:04d}'
    db.session.commit()
    audit('data_request.create', request_id=item.id, type=req_type)

    return jsonify({'data': {
        'radicado': item.radicado,
        'type_label': privacy.REQUEST_TYPES[req_type]['label'],
        'business_days': deadline,
        'due_date': item.due_date.isoformat(),
        'contact_channel': channel,
    }}), 201


# --- Panel ---

def _matching_patients(r):
    """Pacientes cuyo documento (o el de su responsable legal) coincide con el del solicitante."""
    from app.models import Appointment, LegalGuardian, Patient
    guardian_match = (db.session.query(Appointment.patient_id)
                      .join(LegalGuardian, LegalGuardian.appointment_id == Appointment.id)
                      .filter(LegalGuardian.document_number == r.requester_document))
    rows = (Patient.query.filter(or_(Patient.document_id == r.requester_document,
                                     Patient.id.in_(guardian_match)))
            .filter(Patient.anonymized_at.is_(None)).limit(10).all())
    return [{'id': p.id, 'name': p.name, 'document_id': p.document_id,
             'match': 'titular' if p.document_id == r.requester_document else 'responsable'} for p in rows]


@api_v1_bp.route('/admin/privacy/requests')
@admin_required
def admin_list_privacy_requests():
    from app.models import DataRequest

    status = request.args.get('status', 'open')
    page = max(request.args.get('page', 1, type=int), 1)
    query = DataRequest.query
    if status == 'open':
        query = query.filter(DataRequest.status.in_(privacy.REQUEST_OPEN_STATUSES))
        query = query.order_by(DataRequest.due_date.asc(), DataRequest.id.asc())
    else:
        if status in privacy.REQUEST_STATUSES:
            query = query.filter_by(status=status)
        elif status != 'all':
            return jsonify({'error': 'Estado inválido'}), 400
        query = query.order_by(DataRequest.id.desc())
    pagination = query.paginate(page=page, per_page=20, error_out=False)
    today = clinic_now().date()
    return jsonify({
        'data': [_request_dict(r, today) for r in pagination.items],
        'pagination': {'page': pagination.page, 'per_page': pagination.per_page,
                       'total': pagination.total, 'pages': pagination.pages},
        'statuses': [{'value': k, 'label': v} for k, v in privacy.REQUEST_STATUSES.items()],
    })


@api_v1_bp.route('/admin/privacy/requests/<int:request_id>')
@admin_required
def admin_get_privacy_request(request_id):
    from app.models import DataRequest
    item = db.get_or_404(DataRequest, request_id)
    audit('data_request.view', request_id=item.id)
    return jsonify({'data': {**_request_dict(item), 'matching_patients': _matching_patients(item)}})


@api_v1_bp.route('/admin/privacy/requests/<int:request_id>', methods=['PUT'])
@admin_required
def admin_update_privacy_request(request_id):
    """Trámite: enlazar al paciente, pasar a «en trámite», prorrogar o cerrar con respuesta."""
    from app.models import DataRequest, Patient

    item = db.get_or_404(DataRequest, request_id)
    if item.status not in privacy.REQUEST_OPEN_STATUSES:
        return jsonify({'error': 'La solicitud ya está cerrada'}), 409
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not data:
        return jsonify({'error': 'Se esperaba un objeto JSON con cambios'}), 400

    changes = []
    if 'patient_id' in data:
        pid = data['patient_id']
        if pid is not None:
            if not isinstance(pid, int) or isinstance(pid, bool) or not db.session.get(Patient, pid):
                return jsonify({'error': 'Paciente no encontrado'}), 400
        item.patient_id = pid
        changes.append('patient')

    if 'extend' in data:
        reason = _clean(data.get('extend', {}).get('reason') if isinstance(data['extend'], dict) else None, 1000)
        if not reason or len(reason) < 10:
            return jsonify({'error': 'Escribe el motivo de la prórroga: hay que informárselo al titular'}), 400
        if item.extended_at is not None:
            return jsonify({'error': 'La solicitud ya fue prorrogada una vez'}), 409
        if business_days_left(clinic_now().date(), item.due_date) < 0:
            return jsonify({'error': 'El plazo ya venció: la prórroga debe informarse antes del vencimiento'}), 409
        item.due_date = add_business_days(item.due_date, privacy.REQUEST_EXTENSIONS[request_kind(item.type)])
        item.extended_at = datetime.now(timezone.utc)
        item.extension_reason = reason
        changes.append('extend')

    if 'status' in data:
        status = data['status']
        if status not in privacy.REQUEST_STATUSES:
            return jsonify({'error': 'Estado inválido'}), 400
        if status in privacy.REQUEST_OPEN_STATUSES:
            item.status = status
        else:
            summary = _clean(data.get('response_summary'), 4000)
            if not summary or len(summary) < 10:
                return jsonify({'error': 'Escribe un resumen de la respuesta enviada al titular'}), 400
            item.status = status
            item.response_summary = summary
            item.responded_at = datetime.now(timezone.utc)
        changes.append(f'status:{status}')

    if not changes:
        return jsonify({'error': 'No hay cambios'}), 400
    db.session.commit()
    audit('data_request.update', request_id=item.id, changes=','.join(changes))
    return jsonify({'data': {**_request_dict(item), 'matching_patients': _matching_patients(item)}})
