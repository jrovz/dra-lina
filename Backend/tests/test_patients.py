"""
Tests de la fase D del plan de habeas data: gestión de pacientes en el panel
(consultar, rectificar, exportar, revocar y suprimir).
"""
import logging
from datetime import date, datetime, time, timedelta

import pytest
from werkzeug.security import generate_password_hash

from tests.test_phase2 import _payload, _uid, _admin_headers, booking_setup  # noqa: F401
from tests.test_habeas_data import _guardian, _minor

URL = '/api/v1/appointments'


def _book(client, doctor, service, **overrides):
    res = client.post(URL, json=_payload(doctor, service, **overrides))
    assert res.status_code == 201, res.get_json()
    return res.get_json()['data']['id']


def _book_minor(client, doctor, service, **overrides):
    res = client.post(URL, json=_minor(doctor, service, **overrides))
    assert res.status_code == 201, res.get_json()
    return res.get_json()['data']['id']


def _patient_id(db_session, appt_id):
    from app.models import Appointment
    return db_session.get(Appointment, appt_id).patient_id


def _doctor_headers(client, db_session):
    from app.models import User
    username = f'doc_{_uid()}'
    db_session.add(User(username=username, password_hash=generate_password_hash('pass-123'), role='doctor'))
    db_session.commit()
    token = client.post('/api/v1/auth/login',
                        json={'username': username, 'password': 'pass-123'}).get_json()['access_token']
    return {'Authorization': f'Bearer {token}'}


@pytest.fixture
def admin(client, db_session):
    return _admin_headers(client, db_session)


# --- Acceso ---

@pytest.mark.parametrize('method,path', [
    ('get', '/api/v1/admin/patients'),
    ('get', '/api/v1/admin/patients/1'),
    ('put', '/api/v1/admin/patients/1'),
    ('get', '/api/v1/admin/patients/1/export'),
    ('post', '/api/v1/admin/patients/1/revoke-consent'),
    ('post', '/api/v1/admin/patients/1/anonymize'),
    ('put', '/api/v1/admin/guardians/1'),
])
def test_patient_endpoints_require_admin(client, db_session, method, path):
    assert getattr(client, method)(path, json={}).status_code == 401
    doctor = _doctor_headers(client, db_session)
    assert getattr(client, method)(path, json={}, headers=doctor).status_code == 403


# --- Consultar ---

def test_list_and_search_patients(client, db_session, booking_setup, admin):
    doctor, service = booking_setup
    tag = _uid()
    adult_doc = f'AD-{tag}'
    _book(client, doctor, service, name=f'Adulta {tag}', document_id=adult_doc, time='08:00')
    guardian_doc = f'5{tag[:6]}'
    _book_minor(client, doctor, service, name=f'Nino {tag}', time='08:30',
                guardian=_guardian(full_name=f'Mama {tag}', document_number=guardian_doc))

    def search(q):
        res = client.get(f'/api/v1/admin/patients?q={q}', headers=admin)
        assert res.status_code == 200
        return {p['name']: p for p in res.get_json()['data']}

    assert set(search(tag)) == {f'Adulta {tag}', f'Nino {tag}'}
    assert set(search(adult_doc)) == {f'Adulta {tag}'}
    # Buscar por el responsable legal devuelve al menor que representa
    assert set(search(f'Mama {tag}')) == {f'Nino {tag}'}
    assert set(search(guardian_doc)) == {f'Nino {tag}'}

    kid = search(f'Nino {tag}')[f'Nino {tag}']
    assert kid['has_minor_appointments'] is True and kid['appointments_count'] == 1
    assert kid['consent_active'] is True and kid['phone'] is None


def test_patient_file_has_appointments_guardians_and_consents(client, db_session, booking_setup, admin):
    doctor, service = booking_setup
    appt = _book_minor(client, doctor, service)
    pid = _patient_id(db_session, appt)

    res = client.get(f'/api/v1/admin/patients/{pid}', headers=admin)
    assert res.status_code == 200
    data = res.get_json()['data']
    assert data['patient']['id'] == pid
    [a] = data['appointments']
    assert a['is_minor'] is True and a['doctor_name'] == 'Dra. Test'
    assert a['guardian']['full_name'] == 'Madre Prueba'
    assert a['guardian']['relationship_label'] == 'Madre'
    [c] = data['consents']
    assert c['granted_by'] == 'representante' and c['guardian_name'] == 'Madre Prueba'
    assert c['revoked_at'] is None
    # UTC con 'Z'; la cita va en hora local de la clínica, sin zona
    assert c['granted_at'].endswith('Z') and data['patient']['created_at'].endswith('Z')
    assert not a['start_time'].endswith('Z')


def test_audit_log_has_no_personal_data(client, db_session, booking_setup, admin, caplog):
    doctor, service = booking_setup
    doc = f'LOG-{_uid()}'
    pid = _patient_id(db_session, _book(client, doctor, service, name='Nombre Secreto', document_id=doc))
    with caplog.at_level(logging.INFO, logger='audit'):
        client.get(f'/api/v1/admin/patients/{pid}', headers=admin)
        client.get(f'/api/v1/admin/patients/{pid}/export', headers=admin)
    text = caplog.text
    assert f'patient_id={pid}' in text and 'patient.export' in text
    assert 'Nombre Secreto' not in text and doc not in text


def test_unknown_patient_returns_404(client, admin):
    assert client.get('/api/v1/admin/patients/999999', headers=admin).status_code == 404


# --- Rectificar ---

def test_rectify_patient(client, db_session, booking_setup, admin):
    doctor, service = booking_setup
    pid = _patient_id(db_session, _book(client, doctor, service))
    new_doc = f'NEW-{_uid()}'
    res = client.put(f'/api/v1/admin/patients/{pid}', headers=admin, json={
        'name': 'Nombre Corregido', 'document_id': new_doc, 'email': 'nuevo@correo.co', 'age': 31})
    assert res.status_code == 200
    p = res.get_json()['data']['patient']
    assert (p['name'], p['document_id'], p['email'], p['age']) == ('Nombre Corregido', new_doc, 'nuevo@correo.co', 31)


@pytest.mark.parametrize('body', [
    {}, {'name': ''}, {'email': 'no-es-correo'}, {'age': 200}, {'age': '30'},
    {'phone': 'abc'}, {'phone': ''}, {'document_id': ''},
])
def test_rectify_patient_rejects_invalid(client, db_session, booking_setup, admin, body):
    doctor, service = booking_setup
    pid = _patient_id(db_session, _book(client, doctor, service))
    assert client.put(f'/api/v1/admin/patients/{pid}', headers=admin, json=body).status_code == 400


def test_rectify_patient_rejects_duplicate_document(client, db_session, booking_setup, admin):
    doctor, service = booking_setup
    taken = f'TAKEN-{_uid()}'
    _book(client, doctor, service, document_id=taken, time='08:00')
    pid = _patient_id(db_session, _book(client, doctor, service, time='08:30'))
    res = client.put(f'/api/v1/admin/patients/{pid}', headers=admin, json={'document_id': taken})
    assert res.status_code == 409


def test_minor_phone_can_be_cleared(client, db_session, booking_setup, admin):
    doctor, service = booking_setup
    pid = _patient_id(db_session, _book_minor(client, doctor, service, phone='3005556677'))
    res = client.put(f'/api/v1/admin/patients/{pid}', headers=admin, json={'phone': ''})
    assert res.status_code == 200
    assert res.get_json()['data']['patient']['phone'] is None


def test_rectify_guardian(client, db_session, booking_setup, admin):
    from app.models import Appointment
    doctor, service = booking_setup
    appt_id = _book_minor(client, doctor, service)
    gid = db_session.get(Appointment, appt_id).guardian.id

    res = client.put(f'/api/v1/admin/guardians/{gid}', headers=admin,
                     json={'phone': '3201112233', 'relationship': 'tutor_legal'})
    assert res.status_code == 200
    g = res.get_json()['data']['appointments'][0]['guardian']
    assert (g['phone'], g['relationship'], g['full_name']) == ('3201112233', 'tutor_legal', 'Madre Prueba')

    assert client.put(f'/api/v1/admin/guardians/{gid}', headers=admin,
                      json={'relationship': 'vecina'}).status_code == 400
    patient_doc = db_session.get(Appointment, appt_id).patient.document_id
    assert client.put(f'/api/v1/admin/guardians/{gid}', headers=admin,
                      json={'document_number': patient_doc}).status_code == 400


# --- Exportar ---

def test_export_contains_all_holder_data(client, db_session, booking_setup, admin):
    doctor, service = booking_setup
    pid = _patient_id(db_session, _book_minor(client, doctor, service))
    res = client.get(f'/api/v1/admin/patients/{pid}/export', headers=admin)
    assert res.status_code == 200
    assert res.headers['Content-Disposition'] == f'attachment; filename=datos-paciente-{pid}.json'
    assert res.headers['Cache-Control'] == 'no-store'
    body = res.get_json()
    assert body['patient']['id'] == pid and body['exported_at']
    assert body['appointments'][0]['guardian']['document_number']
    assert body['consents'][0]['policy_version'] == 'test-v1'


# --- Revocar ---

def test_revoke_consent_marks_but_keeps_records(client, db_session, booking_setup, admin):
    from app.models import ConsentRecord, Patient
    doctor, service = booking_setup
    pid = _patient_id(db_session, _book(client, doctor, service, time='08:00'))
    doc = db_session.get(Patient, pid).document_id
    _book(client, doctor, service, document_id=doc, time='08:30')  # segunda autorización

    res = client.post(f'/api/v1/admin/patients/{pid}/revoke-consent', headers=admin)
    assert res.status_code == 200 and res.get_json()['data']['revoked'] == 2
    records = ConsentRecord.query.filter_by(patient_id=pid).all()
    assert len(records) == 2 and all(r.revoked_at for r in records)

    again = client.post(f'/api/v1/admin/patients/{pid}/revoke-consent', headers=admin)
    assert again.get_json()['data']['revoked'] == 0


# --- Suprimir ---

def test_anonymize_requires_document_confirmation(client, db_session, booking_setup, admin):
    doctor, service = booking_setup
    pid = _patient_id(db_session, _book(client, doctor, service))
    for body in (None, {}, {'confirm': 'otro'}):
        assert client.post(f'/api/v1/admin/patients/{pid}/anonymize', headers=admin, json=body).status_code == 400


def test_anonymize_leaves_no_identifiable_data(client, db_session, booking_setup, admin):
    from app.models import Appointment, ConsentRecord, LegalGuardian, Patient
    doctor, service = booking_setup
    tag = _uid()
    doc = f'BORRAR-{tag}'
    guardian = _guardian(full_name=f'Mama {tag}', document_number=f'8{tag[:6]}',
                         phone='3150001122', email=f'mama{tag}@correo.co',
                         relationship='otro_representante', relationship_detail='Abuela')
    future = _book_minor(client, doctor, service, name=f'Nino {tag}', document_id=doc,
                         phone='3009998877', email=f'nino{tag}@correo.co', guardian=guardian)
    pid = _patient_id(db_session, future)
    # Una cita pasada (se conserva como estadística, sin identificar)
    past = Appointment(patient_id=pid, service_id=service.id, doctor_id=doctor.id, status='completada',
                       start_time=datetime.combine(date.today() - timedelta(days=30), time(9, 0)))
    db_session.add(past)
    db_session.commit()

    res = client.post(f'/api/v1/admin/patients/{pid}/anonymize', headers=admin, json={'confirm': doc})
    assert res.status_code == 200
    assert res.get_json()['data']['cancelled_appointments'] == 1

    db_session.expire_all()
    p = db_session.get(Patient, pid)
    assert p.anonymized_at is not None
    assert (p.name, p.document_id, p.phone, p.email) == ('Paciente suprimido', f'SUPRIMIDO-{pid}', None, None)

    secrets = [f'Nino {tag}', doc, '3009998877', f'nino{tag}@correo.co', f'Mama {tag}',
               f'8{tag[:6]}', '3150001122', f'mama{tag}@correo.co', 'Abuela']
    rows = []
    for g in LegalGuardian.query.join(Appointment).filter(Appointment.patient_id == pid):
        rows.append(' '.join(str(v) for v in (g.full_name, g.document_number, g.phone, g.email, g.relationship_detail)))
    rows.append(' '.join(str(v) for v in (p.name, p.document_id, p.phone, p.email)))
    dump = ' | '.join(rows)
    for value in secrets:
        assert value not in dump

    for c in ConsentRecord.query.filter_by(patient_id=pid):
        assert c.revoked_at is not None and c.ip_hash is None and c.user_agent is None

    statuses = {a.id: a.status for a in Appointment.query.filter_by(patient_id=pid)}
    assert statuses[future] == 'cancelada' and statuses[past.id] == 'completada'

    # Ya no aparece al buscar por sus datos, y no se puede volver a modificar
    found = client.get(f'/api/v1/admin/patients?q={tag}', headers=admin).get_json()['data']
    assert found == []
    assert client.post(f'/api/v1/admin/patients/{pid}/anonymize', headers=admin,
                       json={'confirm': f'SUPRIMIDO-{pid}'}).status_code == 409
    assert client.put(f'/api/v1/admin/patients/{pid}', headers=admin, json={'name': 'X'}).status_code == 409

    # Si vuelve a reservar con el mismo documento, es un paciente nuevo
    new_appt = _book(client, doctor, service, document_id=doc, time='11:00')
    assert _patient_id(db_session, new_appt) != pid


# --- Citas en el panel ---

def test_admin_appointments_show_doctor_name_and_patient_id(client, db_session, booking_setup, admin):
    doctor, service = booking_setup
    appt = _book(client, doctor, service)
    rows = client.get(f'/api/v1/admin/appointments?doctor_id={doctor.id}', headers=admin).get_json()['data']
    row = next(r for r in rows if r['id'] == appt)
    assert row['doctor_name'] == 'Dra. Test'
    assert row['patient_id'] == _patient_id(db_session, appt)
