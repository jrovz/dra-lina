"""
Tests de la fase B del plan de habeas data (Ley 1581): autorizaciones en la
reserva, señal de menor de edad y responsable legal que lo acompaña.
"""
from datetime import date, datetime, time, timedelta

import pytest
from werkzeug.security import generate_password_hash

from tests.test_phase2 import _payload, _uid, _admin_headers, booking_setup  # noqa: F401

URL = '/api/v1/appointments'


def _guardian(**overrides):
    data = {
        'full_name': 'Madre Prueba', 'document_type': 'CC', 'document_number': f'9{_uid()[:6]}',
        'relationship': 'madre', 'phone': '3109876543', 'email': 'madre@correo.co',
        'accompanies': True,
    }
    data.update(overrides)
    return data


def _minor(doctor, service, **overrides):
    base = dict(age=7, is_minor=True, phone='', guardian=_guardian(), time='10:00')
    base.update(overrides)
    return _payload(doctor, service, **base)


# --- Textos de autorización ---

def test_consent_endpoint_exposes_version_and_texts(client):
    res = client.get('/api/v1/privacy/consent')
    assert res.status_code == 200
    data = res.get_json()['data']
    assert data['policy_version'] == 'test-v1'
    assert set(data['texts']) == {'general', 'sensitive', 'reminders', 'guardian_declaration'}
    assert data['adult_age'] == 18
    assert [d['value'] for d in data['document_types']] == ['CC', 'CE', 'PA', 'PPT']
    # El orden de las opciones se conserva ("Otro representante" al final)
    assert [r['value'] for r in data['relationships']] == ['madre', 'padre', 'tutor_legal', 'otro_representante']


# --- Autorizaciones obligatorias ---

@pytest.mark.parametrize('consent', [
    None,
    {'policy_version': 'test-v1', 'general': True},
    {'policy_version': 'test-v1', 'general': True, 'sensitive': False},
    {'policy_version': 'test-v1', 'general': 'true', 'sensitive': True},
    {'policy_version': 'version-vieja', 'general': True, 'sensitive': True},
    {'policy_version': 'test-v1', 'general': True, 'sensitive': True, 'reminders': 'si'},
])
def test_booking_requires_valid_consent(client, booking_setup, consent):
    doctor, service = booking_setup
    res = client.post(URL, json=_payload(doctor, service, consent=consent))
    assert res.status_code == 400


def test_adult_booking_records_consent_proof(client, db_session, booking_setup):
    from app.models import Appointment, ConsentRecord
    doctor, service = booking_setup
    payload = _payload(doctor, service)
    payload['consent']['reminders'] = True
    res = client.post(URL, json=payload, headers={'User-Agent': 'pytest-navegador'},
                      environ_base={'REMOTE_ADDR': '203.0.113.7'})
    assert res.status_code == 201
    appt = db_session.get(Appointment, res.get_json()['data']['id'])
    assert appt.is_minor is False and appt.guardian is None

    record = ConsentRecord.query.filter_by(appointment_id=appt.id).one()
    assert record.patient_id == appt.patient_id
    assert record.policy_version == 'test-v1'
    assert (record.scope_general, record.scope_sensitive, record.scope_reminders) == (True, True, True)
    assert record.granted_by == 'titular' and record.guardian_id is None
    assert record.user_agent == 'pytest-navegador'
    assert len(record.text_hash) == 64
    # La IP no se guarda en claro
    assert record.ip_hash and '203.0.113.7' not in record.ip_hash and len(record.ip_hash) == 64
    assert record.revoked_at is None


def test_reminders_default_to_false(client, db_session, booking_setup):
    from app.models import ConsentRecord
    doctor, service = booking_setup
    res = client.post(URL, json=_payload(doctor, service))
    record = ConsentRecord.query.filter_by(appointment_id=res.get_json()['data']['id']).one()
    assert record.scope_reminders is False


def test_adult_still_requires_phone(client, booking_setup):
    doctor, service = booking_setup
    assert client.post(URL, json=_payload(doctor, service, phone='')).status_code == 400


# --- Señal de menor de edad ---

def test_is_minor_flag_is_required_and_boolean(client, booking_setup):
    doctor, service = booking_setup
    payload = _payload(doctor, service)
    del payload['is_minor']
    assert client.post(URL, json=payload).status_code == 400
    assert client.post(URL, json=_payload(doctor, service, is_minor='no')).status_code == 400


def test_minor_flag_contradicting_age_is_rejected(client, booking_setup):
    doctor, service = booking_setup
    # Marcó "para mí" con edad de menor
    res = client.post(URL, json=_payload(doctor, service, age=15))
    assert res.status_code == 400
    assert 'menor' in res.get_json()['error']
    # Marcó "menor" con edad de adulto
    res = client.post(URL, json=_minor(doctor, service, age=18))
    assert res.status_code == 400
    assert '18' in res.get_json()['error']


def test_minor_booking_stores_guardian_and_consent(client, db_session, booking_setup):
    from app.models import Appointment, ConsentRecord, Patient
    doctor, service = booking_setup
    guardian = _guardian(relationship='otro_representante', relationship_detail='Abuela con custodia')
    res = client.post(URL, json=_minor(doctor, service, guardian=guardian))
    assert res.status_code == 201
    body = res.get_json()['data']
    assert body['is_minor'] is True

    appt = db_session.get(Appointment, body['id'])
    assert appt.is_minor is True
    assert appt.patient.phone is None  # el contacto es el del responsable
    g = appt.guardian
    assert (g.full_name, g.relationship, g.relationship_detail, g.accompanies) == (
        'Madre Prueba', 'otro_representante', 'Abuela con custodia', True)
    assert g.email == 'madre@correo.co'

    record = ConsentRecord.query.filter_by(appointment_id=appt.id).one()
    assert record.granted_by == 'representante' and record.guardian_id == g.id
    assert Patient.query.filter_by(document_id=appt.patient.document_id).count() == 1


def test_minor_text_hash_differs_from_adult(app):
    from app import privacy
    with app.test_request_context():
        assert privacy.text_hash(True) != privacy.text_hash(False)


@pytest.mark.parametrize('guardian', [
    None,
    'Madre',
    {},
    _guardian(full_name=''),
    _guardian(full_name='x' * 101),
    _guardian(document_type='TI'),          # el responsable debe ser mayor de edad
    _guardian(document_number='12'),
    _guardian(document_number='12.345.678'),
    _guardian(relationship='vecina'),
    _guardian(relationship='otro_representante'),  # sin detalle
    _guardian(phone='abc'),
    _guardian(email='no-es-correo'),
    _guardian(accompanies=False),
    _guardian(accompanies='true'),
])
def test_minor_requires_valid_guardian(client, booking_setup, guardian):
    doctor, service = booking_setup
    assert client.post(URL, json=_minor(doctor, service, guardian=guardian)).status_code == 400


def test_guardian_document_cannot_match_minor(client, booking_setup):
    doctor, service = booking_setup
    doc = f'77{_uid()[:6]}'
    payload = _minor(doctor, service, document_id=doc, guardian=_guardian(document_number=doc))
    assert client.post(URL, json=payload).status_code == 400


def test_adult_booking_ignores_guardian_payload(client, db_session, booking_setup):
    from app.models import Appointment, LegalGuardian
    doctor, service = booking_setup
    res = client.post(URL, json=_payload(doctor, service, guardian=_guardian()))
    assert res.status_code == 201
    appt = db_session.get(Appointment, res.get_json()['data']['id'])
    assert appt.guardian is None
    assert LegalGuardian.query.filter_by(appointment_id=appt.id).count() == 0


def test_failed_booking_leaves_no_consent_or_guardian(client, db_session, booking_setup):
    """Si la franja ya está ocupada, no queda autorización ni responsable huérfanos."""
    from app.models import ConsentRecord, LegalGuardian
    doctor, service = booking_setup
    assert client.post(URL, json=_payload(doctor, service, time='11:30')).status_code == 201
    before = (ConsentRecord.query.count(), LegalGuardian.query.count())
    res = client.post(URL, json=_minor(doctor, service, time='11:30'))
    assert res.status_code == 409
    assert (ConsentRecord.query.count(), LegalGuardian.query.count()) == before


# --- Panel ---

def test_admin_appointments_show_minor_badge_and_guardian_contact(client, db_session, booking_setup):
    doctor, service = booking_setup
    adult = client.post(URL, json=_payload(doctor, service, time='08:00')).get_json()['data']['id']
    minor = client.post(URL, json=_minor(doctor, service, time='08:30')).get_json()['data']['id']
    headers = _admin_headers(client, db_session)

    res = client.get(f'/api/v1/admin/appointments?doctor_id={doctor.id}&per_page=50', headers=headers)
    rows = {r['id']: r for r in res.get_json()['data']}

    assert rows[adult]['is_minor'] is False
    assert rows[adult]['contact_phone'] == '3001234567'
    assert rows[adult]['contact_relationship'] is None

    assert rows[minor]['is_minor'] is True
    assert rows[minor]['contact_name'] == 'Madre Prueba'
    assert rows[minor]['contact_phone'] == '3109876543'
    assert rows[minor]['contact_relationship'] == 'Madre'
    assert rows[minor]['guardian_accompanies'] is True
    assert rows[minor]['patient_document']


def test_dashboard_counts_minors_today(client, db_session, booking_setup, monkeypatch):
    from app.models import Appointment, LegalGuardian, Patient
    from app.services import booking
    doctor, service = booking_setup
    today = date.today()
    monkeypatch.setattr(booking, 'clinic_now', lambda: datetime.combine(today, time(6, 0)))

    headers = _admin_headers(client, db_session)
    before = client.get('/api/v1/admin/dashboard/stats', headers=headers).get_json()['data']

    kid = Patient(name='Niño', document_id=f'RC-{_uid()}', age=4)
    db_session.add(kid)
    appt = Appointment(patient=kid, service_id=service.id, doctor_id=doctor.id, is_minor=True,
                       start_time=datetime.combine(today, time(9, 0)))
    db_session.add(appt)
    db_session.add(LegalGuardian(appointment=appt, full_name='Padre', document_type='CC',
                                 document_number='1234567', relationship='padre', phone='3001112233'))
    cancelled = Appointment(patient=kid, service_id=service.id, doctor_id=doctor.id, is_minor=True,
                            status='cancelada', start_time=datetime.combine(today, time(10, 0)))
    db_session.add(cancelled)
    db_session.commit()

    after = client.get('/api/v1/admin/dashboard/stats', headers=headers).get_json()['data']
    assert after['minors_today'] == before['minors_today'] + 1
    assert after['appointments_today'] == before['appointments_today'] + 1  # la cancelada no cuenta

