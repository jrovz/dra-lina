"""
Tests de la fase 2: reserva pública validada, horarios en la API v1,
errores en JSON y comando create-admin.
"""
import uuid
from datetime import date, time, timedelta

import pytest
from werkzeug.security import generate_password_hash


def _uid():
    return uuid.uuid4().hex[:8]


@pytest.fixture
def booking_setup(db_session):
    """Médico con horario todos los días 08:00-12:00 y un servicio de 30 min."""
    from app.models import User, DoctorProfile, WorkSchedule, Service

    doctor = User(username=f'dr_{_uid()}', password_hash=generate_password_hash('x'), role='doctor')
    service = Service(name=f'Consulta {_uid()}', duration_minutes=30, price=50.0)
    db_session.add_all([doctor, service])
    db_session.flush()
    db_session.add(DoctorProfile(user_id=doctor.id, name='Dra. Test', specialty='General',
                                 works_holidays=True))
    for day in range(7):
        db_session.add(WorkSchedule(doctor_id=doctor.id, day_of_week=day,
                                    start_time=time(8, 0), end_time=time(12, 0), is_active=True))
    db_session.commit()
    return doctor, service


def _payload(doctor, service, **overrides):
    tomorrow = date.today() + timedelta(days=1)
    data = {
        'name': 'Paciente Prueba', 'document_id': f'DOC-{_uid()}', 'phone': '3001234567',
        'age': 30, 'service_id': service.id, 'doctor_id': doctor.id,
        'date': tomorrow.isoformat(), 'time': '09:00',
        'is_minor': False,
        'consent': {'policy_version': 'test-v1', 'general': True, 'sensitive': True},
    }
    data.update(overrides)
    return data


# --- Reserva pública (OWASP-A01-002 / A06-001) ---

def test_booking_happy_path(client, booking_setup):
    doctor, service = booking_setup
    res = client.post('/api/v1/appointments', json=_payload(doctor, service))
    assert res.status_code == 201
    body = res.get_json()
    assert body['data']['status'] == 'pendiente_confirmacion'
    assert 'confirmation_token' not in body


def test_booking_does_not_overwrite_existing_patient(client, db_session, booking_setup):
    from app.models import Patient
    doctor, service = booking_setup
    doc_id = f'DOC-{_uid()}'
    db_session.add(Patient(name='Original', document_id=doc_id, phone='111', age=40, email='a@a.co'))
    db_session.commit()

    res = client.post('/api/v1/appointments', json=_payload(
        doctor, service, document_id=doc_id, name='Atacante', phone='3009999999', email='evil@x.co'))
    assert res.status_code == 201

    patient = Patient.query.filter_by(document_id=doc_id).first()
    db_session.refresh(patient)
    assert (patient.name, patient.phone, patient.email) == ('Original', '111', 'a@a.co')


def test_booking_rejects_past_date(client, booking_setup):
    doctor, service = booking_setup
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    res = client.post('/api/v1/appointments', json=_payload(doctor, service, date=yesterday))
    assert res.status_code == 400


def test_booking_rejects_time_outside_schedule(client, booking_setup):
    doctor, service = booking_setup
    res = client.post('/api/v1/appointments', json=_payload(doctor, service, time='15:00'))
    assert res.status_code == 409


def test_booking_rejects_unknown_or_non_doctor(client, db_session, booking_setup):
    from app.models import User
    _, service = booking_setup
    admin = User(username=f'adm_{_uid()}', password_hash='x', role='admin')
    db_session.add(admin)
    db_session.commit()
    res = client.post('/api/v1/appointments', json=_payload(admin, service))
    assert res.status_code == 404


def test_booking_rejects_double_booking_same_doctor(client, booking_setup):
    doctor, service = booking_setup
    first = client.post('/api/v1/appointments', json=_payload(doctor, service, time='10:00'))
    second = client.post('/api/v1/appointments', json=_payload(doctor, service, time='10:15'))
    assert first.status_code == 201
    assert second.status_code == 409


def test_booking_rejects_invalid_fields(client, booking_setup):
    doctor, service = booking_setup
    assert client.post('/api/v1/appointments',
                       json=_payload(doctor, service, age=500)).status_code == 400
    assert client.post('/api/v1/appointments',
                       json=_payload(doctor, service, name='x' * 300)).status_code == 400
    assert client.post('/api/v1/appointments',
                       json=_payload(doctor, service, doctor_id='abc')).status_code == 400


# --- Horarios en la API v1 ---

def _admin_headers(client, db_session):
    from app.models import User
    username = f'adm_{_uid()}'
    db_session.add(User(username=username, password_hash=generate_password_hash('pass-123'), role='admin'))
    db_session.commit()
    token = client.post('/api/v1/auth/login',
                        json={'username': username, 'password': 'pass-123'}).get_json()['access_token']
    return {'Authorization': f'Bearer {token}'}


def test_schedule_get_and_update(client, db_session, booking_setup):
    doctor, _ = booking_setup
    headers = _admin_headers(client, db_session)

    res = client.get(f'/api/v1/admin/doctors/{doctor.id}/schedule', headers=headers)
    assert res.status_code == 200
    assert len(res.get_json()['data']['days']) == 7

    res = client.put(f'/api/v1/admin/doctors/{doctor.id}/schedule', headers=headers, json={'days': [
        {'day_of_week': 0, 'is_active': True, 'ranges': [{'start_time': '13:00', 'end_time': '17:00'}]},
        {'day_of_week': 1, 'is_active': False},
    ]})
    assert res.status_code == 200
    days = res.get_json()['data']['days']
    assert days[0] == {'day_of_week': 0, 'is_active': True,
                       'ranges': [{'start_time': '13:00', 'end_time': '17:00'}]}
    assert days[1]['is_active'] is False


def test_schedule_rejects_invalid_ranges(client, db_session, booking_setup):
    doctor, _ = booking_setup
    headers = _admin_headers(client, db_session)
    url = f'/api/v1/admin/doctors/{doctor.id}/schedule'
    bad = [
        {'days': 'no'},
        {'days': [{'day_of_week': 9, 'is_active': True, 'ranges': [{'start_time': '08:00', 'end_time': '09:00'}]}]},
        {'days': [{'day_of_week': 0, 'is_active': True, 'ranges': [{'start_time': '12:00', 'end_time': '08:00'}]}]},
        {'days': [{'day_of_week': 0, 'is_active': True, 'ranges': [{'start_time': '8am', 'end_time': '09:00'}]}]},
        {'days': [{'day_of_week': 0, 'is_active': True, 'ranges': []}]},
        {'days': [{'day_of_week': 0, 'is_active': True, 'ranges': [
            {'start_time': '08:00', 'end_time': '12:00'}, {'start_time': '11:00', 'end_time': '14:00'}]}]},
    ]
    for body in bad:
        assert client.put(url, headers=headers, json=body).status_code == 400


def test_update_doctor(client, db_session, booking_setup):
    from app.models import User
    doctor, _ = booking_setup
    headers = _admin_headers(client, db_session)
    url = f'/api/v1/admin/doctors/{doctor.id}'
    old_hash = doctor.password_hash
    username = f'dra_{_uid()}'

    res = client.put(url, headers=headers, json={
        'name': '  Dra. Editada ', 'username': username, 'specialty': 'Pediatría', 'bio': 'Nueva presentación'})
    assert res.status_code == 200
    public = next(d for d in client.get('/api/v1/doctors').get_json()['data'] if d['id'] == doctor.id)
    assert (public['name'], public['specialty'], public['bio']) == ('Dra. Editada', 'Pediatría', 'Nueva presentación')
    # Sin contraseña en la petición se conserva la anterior
    user = db_session.get(User, doctor.id)
    assert user.username == username
    assert user.password_hash == old_hash


def test_update_doctor_rejects_invalid_data(client, db_session, booking_setup):
    from app.models import User
    doctor, _ = booking_setup
    headers = _admin_headers(client, db_session)
    url = f'/api/v1/admin/doctors/{doctor.id}'
    for body in ({'name': '  '}, {'specialty': ''}, {'username': None}, {'name': 'x' * 101}, {'password': 123}):
        assert client.put(url, headers=headers, json=body).status_code == 400
    taken = User.query.filter_by(role='admin').first().username
    assert client.put(url, headers=headers, json={'username': taken}).status_code == 409
    assert client.put(url, json={'name': 'Otro'}).status_code == 401


def test_schedule_requires_admin(client, booking_setup):
    doctor, _ = booking_setup
    assert client.get(f'/api/v1/admin/doctors/{doctor.id}/schedule').status_code == 401


# --- Rutas antiguas eliminadas y errores en JSON ---

@pytest.mark.parametrize('url', ['/', '/blog', '/reservar', '/admin/login', '/api/slots'])
def test_legacy_routes_are_gone(client, url):
    res = client.get(url)
    assert res.status_code in (404, 405)
    assert res.is_json


def test_unknown_route_returns_json_404(client):
    res = client.get('/no-existe')
    assert res.status_code == 404
    assert res.get_json() == {'error': 'Recurso no encontrado'}


# --- Comando create-admin ---

def test_create_admin_command(app, db_session, monkeypatch):
    from app.models import User
    username = f'cli_{_uid()}'
    runner = app.test_cli_runner()

    monkeypatch.setenv('ADMIN_PASSWORD', 'corta')
    assert runner.invoke(args=['create-admin', '--username', username]).exit_code != 0

    monkeypatch.setenv('ADMIN_PASSWORD', 'una-clave-bastante-larga')
    result = runner.invoke(args=['create-admin', '--username', username])
    assert result.exit_code == 0, result.output
    assert User.query.filter_by(username=username).first().role == 'admin'

    # Repetir sin --reset-password falla; con el flag cambia la contraseña
    assert runner.invoke(args=['create-admin', '--username', username]).exit_code != 0
    assert runner.invoke(args=['create-admin', '--username', username, '--reset-password']).exit_code == 0


def test_new_users_default_to_least_privilege(db_session):
    from app.models import User
    user = User(username=f'u_{_uid()}', password_hash='x')
    db_session.add(user)
    db_session.commit()
    assert user.role == 'doctor'


# --- Ajustes tras la revisión de código ---

def test_past_slots_today_are_not_offered(app, booking_setup):
    from datetime import datetime
    from app.services.booking import get_available_slots
    doctor, _ = booking_setup
    today = date.today()
    slots = get_available_slots(doctor.id, today, 30, now=datetime.combine(today, time(10, 0)))
    assert '09:30' not in slots and '10:00' not in slots
    assert '10:15' in slots


def test_booking_uses_clinic_timezone(app, booking_setup, monkeypatch):
    """Una franja futura en hora de la clínica no se rechaza aunque el servidor esté en otra zona."""
    from datetime import datetime
    from app.services import booking
    doctor, service = booking_setup
    tomorrow = date.today() + timedelta(days=1)
    clinic_now = datetime.combine(tomorrow, time(8, 30))
    monkeypatch.setattr(booking, 'clinic_now', lambda: clinic_now)
    start = datetime.combine(tomorrow, time(9, 0))
    assert booking.validate_booking(doctor.id, service, start) is None


def test_booking_accepts_age_zero(client, booking_setup):
    doctor, service = booking_setup
    res = client.post('/api/v1/appointments', json=_payload(
        doctor, service, age=0, time='11:00', is_minor=True, phone='',
        guardian={'full_name': 'Madre Prueba', 'document_type': 'CC', 'document_number': '12345678',
                  'relationship': 'madre', 'phone': '3001234567', 'accompanies': True}))
    assert res.status_code == 201


def test_booking_rejects_non_object_and_blank_fields(client, booking_setup):
    doctor, service = booking_setup
    assert client.post('/api/v1/appointments', json=[1, 2]).status_code == 400
    assert client.post('/api/v1/appointments', json=_payload(doctor, service, name='   ')).status_code == 400


def test_schedule_rejects_non_boolean_is_active(client, db_session, booking_setup):
    doctor, _ = booking_setup
    res = client.put(f'/api/v1/admin/doctors/{doctor.id}/schedule',
                     headers=_admin_headers(client, db_session),
                     json={'days': [{'day_of_week': 0, 'is_active': 'false'}]})
    assert res.status_code == 400


def test_media_serves_generated_images_safely(app, client, tmp_path, monkeypatch):
    monkeypatch.setitem(app.config, 'GENERATED_IMAGES_DIR', str(tmp_path))
    (tmp_path / 'gen_test.png').write_bytes(b'\x89PNG fake')
    res = client.get('/api/v1/media/gen_test.png')
    assert res.status_code == 200
    res.close()  # send_from_directory deja el archivo abierto hasta cerrar la respuesta
    assert client.get('/api/v1/media/..%2Fconfig.py').status_code == 404
    assert client.get('/api/v1/media/secret.txt').status_code == 404


def test_method_not_allowed_keeps_allow_header(client):
    res = client.delete('/api/v1/services')
    assert res.status_code == 405
    assert 'Allow' in res.headers
    assert res.get_json() == {'error': 'Método no permitido'}


def test_next_slot_returns_first_free_time(client, booking_setup, monkeypatch):
    from datetime import datetime
    from app.services import booking
    doctor, service = booking_setup
    tomorrow = date.today() + timedelta(days=1)
    monkeypatch.setattr(booking, 'clinic_now', lambda: datetime.combine(tomorrow, time(9, 50)))
    data = client.get(f'/api/v1/next-slot?service_id={service.id}').get_json()['data']
    assert data['date'] == tomorrow.isoformat()
    assert data['time'] == '10:00'
    assert data['service_id'] == service.id
