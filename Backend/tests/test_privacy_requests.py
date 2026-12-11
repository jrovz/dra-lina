"""
Tests de la fase C del plan de habeas data: canal de solicitudes de los titulares
y plazos en días hábiles colombianos (Ley 1581 arts. 14 y 15).
"""
import logging
from datetime import date, datetime

import pytest

from app.services.business_days import add_business_days, business_days_left, is_business_day
from tests.test_phase2 import _admin_headers, _payload, _uid, booking_setup  # noqa: F401

URL = '/api/v1/privacy/requests'
MODULE = 'app.routes.api_v1.privacy_requests'


# --- Días hábiles ---

@pytest.mark.parametrize('day,expected', [
    (date(2026, 12, 11), True),    # viernes
    (date(2026, 12, 12), False),   # sábado
    (date(2026, 12, 13), False),   # domingo
    (date(2026, 12, 25), False),   # Navidad
    (date(2026, 12, 8), False),    # Inmaculada Concepción
    (date(2027, 1, 11), False),    # Reyes Magos, trasladado a lunes
    (date(2027, 1, 6), True),      # el 6 de enero no es festivo si se traslada
    (date(2026, 7, 20), False),    # Independencia
])
def test_is_business_day(day, expected):
    assert is_business_day(day) is expected


@pytest.mark.parametrize('start,days,expected', [
    (date(2026, 12, 11), 10, date(2026, 12, 28)),  # salta fines de semana y el 25
    (date(2026, 12, 11), 15, date(2027, 1, 5)),    # salta además el 1.º de enero
    (date(2026, 12, 12), 1, date(2026, 12, 14)),   # radicada un sábado: cuenta desde el lunes
    (date(2027, 1, 8), 1, date(2027, 1, 12)),      # viernes -> salta el lunes festivo
    (date(2026, 12, 28), 8, date(2027, 1, 8)),     # prórroga de un reclamo
])
def test_add_business_days(start, days, expected):
    assert add_business_days(start, days) == expected


def test_business_days_left():
    assert business_days_left(date(2026, 12, 11), date(2026, 12, 28)) == 10
    assert business_days_left(date(2026, 12, 28), date(2026, 12, 28)) == 0
    assert business_days_left(date(2026, 12, 29), date(2026, 12, 28)) == -1
    assert business_days_left(date(2027, 1, 5), date(2026, 12, 28)) == -5  # 29, 30, 31, 4, 5


def test_add_business_days_rejects_zero():
    with pytest.raises(ValueError):
        add_business_days(date(2026, 12, 11), 0)


# --- Formulario público ---

def _request(**overrides):
    body = {
        'type': 'consulta',
        'requester_name': 'Titular Prueba',
        'requester_document': f'9{_uid()[:7]}',
        'acting_as': 'titular',
        'contact_channel': 'email',
        'contact_value': 'titular@correo.co',
        'accept_policy': True,
    }
    body.update(overrides)
    return body


@pytest.fixture
def fixed_today(monkeypatch):
    """Fija «hoy» en la clínica: viernes 11 de diciembre de 2026."""
    monkeypatch.setattr(f'{MODULE}.clinic_now', lambda: datetime(2026, 12, 11, 9, 0))


def test_request_options(client):
    res = client.get(f'{URL}/options')
    assert res.status_code == 200
    data = res.get_json()['data']
    assert data['policy_version'] == 'test-v1'
    types = {t['value']: t for t in data['types']}
    assert types['consulta']['business_days'] == 10 and types['supresion']['business_days'] == 15
    assert types['actualizacion']['needs_description'] is True


@pytest.mark.parametrize('req_type,due', [
    ('consulta', '2026-12-28'),
    ('prueba_autorizacion', '2026-12-28'),
    ('actualizacion', '2027-01-05'),
    ('revocatoria', '2027-01-05'),
    ('supresion', '2027-01-05'),
    ('queja', '2027-01-05'),
])
def test_create_request_returns_radicado_and_deadline(client, db_session, fixed_today, req_type, due):
    from app.models import DataRequest
    res = client.post(URL, json=_request(type=req_type, description='Corregir mi celular, por favor'))
    assert res.status_code == 201, res.get_json()
    data = res.get_json()['data']
    assert data['due_date'] == due
    assert data['radicado'].startswith('HD-2026-')
    # Nunca devuelve datos personales
    assert set(data) == {'radicado', 'type_label', 'business_days', 'due_date', 'contact_channel'}
    stored = DataRequest.query.filter_by(radicado=data['radicado']).one()
    assert stored.status == 'recibida' and stored.policy_version == 'test-v1' and len(stored.ip_hash) == 64


@pytest.mark.parametrize('overrides', [
    {'type': 'otra'},
    {'requester_name': ''},
    {'requester_document': 'a b'},
    {'acting_as': 'vecino'},
    {'acting_as': 'representante'},  # falta a quién representa
    {'contact_channel': 'fax'},
    {'contact_value': 'no-es-correo'},
    {'contact_channel': 'phone', 'contact_value': 'abc'},
    {'accept_policy': False},
    {'accept_policy': 'true'},
    {'type': 'actualizacion'},  # sin descripción
    {'description': 'x' * 2001},
    {'description': 123},
])
def test_create_request_rejects_invalid(client, overrides):
    assert client.post(URL, json=_request(**overrides)).status_code == 400


def test_representative_request(client, db_session):
    from app.models import DataRequest
    res = client.post(URL, json=_request(acting_as='representante', on_behalf_of='Hija Menor',
                                         contact_channel='phone', contact_value='3001112233'))
    assert res.status_code == 201
    stored = DataRequest.query.filter_by(radicado=res.get_json()['data']['radicado']).one()
    assert (stored.acting_as, stored.on_behalf_of, stored.contact_channel) == ('representante', 'Hija Menor', 'phone')


def test_audit_log_has_no_personal_data(client, caplog):
    with caplog.at_level(logging.INFO, logger='audit'):
        client.post(URL, json=_request(requester_name='Nombre Reservado', requester_document='77700011'))
    assert 'data_request.create' in caplog.text
    assert 'Nombre Reservado' not in caplog.text and '77700011' not in caplog.text


# --- Panel ---

@pytest.fixture
def admin(client, db_session):
    return _admin_headers(client, db_session)


def _create(client, **overrides):
    res = client.post(URL, json=_request(**overrides))
    assert res.status_code == 201, res.get_json()
    from app.models import DataRequest
    return DataRequest.query.filter_by(radicado=res.get_json()['data']['radicado']).one().id


def test_admin_endpoints_require_admin(client):
    assert client.get('/api/v1/admin/privacy/requests').status_code == 401
    assert client.get('/api/v1/admin/privacy/requests/1').status_code == 401
    assert client.put('/api/v1/admin/privacy/requests/1', json={}).status_code == 401


def test_admin_list_open_sorted_by_due_date(client, db_session, admin, fixed_today):
    claim = _create(client, type='supresion')
    query = _create(client, type='consulta')
    rows = client.get('/api/v1/admin/privacy/requests', headers=admin).get_json()['data']
    ids = [r['id'] for r in rows]
    assert ids.index(query) < ids.index(claim)  # la consulta vence antes
    row = next(r for r in rows if r['id'] == query)
    assert row['days_left'] == 10 and row['overdue'] is False and row['can_extend'] is True
    assert row['type_label'] and row['status_label'] == 'Recibida'
    assert client.get('/api/v1/admin/privacy/requests?status=otro', headers=admin).status_code == 400


def test_admin_detail_suggests_matching_patients(client, db_session, admin, booking_setup):
    doctor, service = booking_setup
    doc = f'MATCH-{_uid()}'
    assert client.post('/api/v1/appointments', json=_payload(doctor, service, document_id=doc)).status_code == 201
    rid = _create(client, requester_document=doc)
    data = client.get(f'/api/v1/admin/privacy/requests/{rid}', headers=admin).get_json()['data']
    [match] = data['matching_patients']
    assert match['document_id'] == doc and match['match'] == 'titular'

    res = client.put(f'/api/v1/admin/privacy/requests/{rid}', headers=admin,
                     json={'patient_id': match['id'], 'status': 'en_tramite'})
    assert res.status_code == 200
    body = res.get_json()['data']
    assert body['patient']['id'] == match['id'] and body['status'] == 'en_tramite'
    # La solicitud aparece en la ficha del paciente
    file = client.get(f"/api/v1/admin/patients/{match['id']}", headers=admin).get_json()['data']
    assert [r['id'] for r in file['data_requests']] == [rid]


def test_close_requires_response_summary(client, db_session, admin):
    rid = _create(client)
    url = f'/api/v1/admin/privacy/requests/{rid}'
    assert client.put(url, headers=admin, json={'status': 'respondida'}).status_code == 400
    res = client.put(url, headers=admin, json={'status': 'respondida',
                                               'response_summary': 'Se envió copia de los datos por correo.'})
    assert res.status_code == 200
    body = res.get_json()['data']
    assert body['responded_at'] and body['days_left'] is None and body['can_extend'] is False
    # Cerrada: no se puede modificar
    assert client.put(url, headers=admin, json={'status': 'en_tramite'}).status_code == 409


def test_extension_once_with_reason(client, db_session, admin, fixed_today):
    rid = _create(client, type='supresion')  # vence el 5 de enero de 2027
    url = f'/api/v1/admin/privacy/requests/{rid}'
    assert client.put(url, headers=admin, json={'extend': {'reason': 'corto'}}).status_code == 400
    res = client.put(url, headers=admin, json={'extend': {'reason': 'Hay que revisar la historia de varias sedes.'}})
    assert res.status_code == 200
    body = res.get_json()['data']
    assert body['due_date'] == '2027-01-18'  # 6, 7, 8, 12, 13, 14, 15, 18 (el 11 es festivo)
    assert body['extended_at'] and body['can_extend'] is False
    assert client.put(url, headers=admin, json={'extend': {'reason': 'Otra prórroga más larga'}}).status_code == 409


def test_overdue_request_cannot_be_extended(client, db_session, admin, monkeypatch, fixed_today):
    rid = _create(client)  # consulta, vence el 28 de diciembre
    monkeypatch.setattr(f'{MODULE}.clinic_now', lambda: datetime(2026, 12, 29, 9, 0))
    row = client.get(f'/api/v1/admin/privacy/requests/{rid}', headers=admin).get_json()['data']
    assert row['overdue'] is True and row['days_left'] == -1 and row['can_extend'] is False
    res = client.put(f'/api/v1/admin/privacy/requests/{rid}', headers=admin,
                     json={'extend': {'reason': 'Necesitamos más tiempo para responder'}})
    assert res.status_code == 409


def test_update_rejects_invalid(client, db_session, admin):
    rid = _create(client)
    url = f'/api/v1/admin/privacy/requests/{rid}'
    for body in ({}, {'status': 'archivada'}, {'patient_id': 999999}, {'patient_id': 'x'}):
        assert client.put(url, headers=admin, json=body).status_code == 400


def test_dashboard_counts_open_and_overdue(client, db_session, admin, monkeypatch):
    from app.models import DataRequest
    before = client.get('/api/v1/admin/dashboard/stats', headers=admin).get_json()['data']
    rid = _create(client)
    db_session.get(DataRequest, rid).due_date = date(2020, 1, 2)  # vencida
    db_session.commit()
    after = client.get('/api/v1/admin/dashboard/stats', headers=admin).get_json()['data']
    assert after['data_requests_open'] == before['data_requests_open'] + 1
    assert after['data_requests_overdue'] == before['data_requests_overdue'] + 1
