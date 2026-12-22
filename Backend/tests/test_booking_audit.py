"""Regresiones de la auditoría del sistema de citas (diciembre de 2026)."""
from datetime import date, datetime, time, timedelta

import pytest

from tests.test_habeas_data import _minor
from tests.test_phase2 import _admin_headers, _payload, _uid, booking_setup  # noqa: F401

URL = '/api/v1/appointments'
ADMIN = '/api/v1/admin'


@pytest.fixture
def admin(client, db_session):
    return _admin_headers(client, db_session)


@pytest.fixture
def known_patient(db_session):
    from app.models import Patient
    patient = Patient(name='María Real', document_id=f'DOC-{_uid()}', phone='3001111111', age=40)
    db_session.add(patient)
    db_session.commit()
    return patient


def _book(client, doctor, service, **overrides):
    res = client.post(URL, json=_payload(doctor, service, **overrides))
    assert res.status_code == 201, res.get_json()
    return res.get_json()['data']


def _row(client, admin, doctor, appt_id):
    rows = client.get(f'{ADMIN}/appointments?doctor_id={doctor.id}', headers=admin).get_json()['data']
    return next(r for r in rows if r['id'] == appt_id)


def _set_status(client, admin, appt_id, status):
    return client.put(f'{ADMIN}/appointments/{appt_id}', headers=admin, json={'status': status})


# --- Identidad y contacto ---

def test_response_never_reveals_the_registered_name(client, booking_setup, known_patient):
    res = client.post(URL, json=_payload(*booking_setup, document_id=known_patient.document_id, name='Curioso'))
    assert res.status_code == 201
    assert res.get_json()['data']['patient_name'] == 'Curioso'
    assert 'María Real' not in res.get_data(as_text=True)


def test_panel_shows_new_contact_and_flags_differences(client, admin, booking_setup, known_patient):
    doctor, service = booking_setup
    appt = _book(client, doctor, service, document_id=known_patient.document_id,
                 name='Otra Persona', phone='3009999999')
    row = _row(client, admin, doctor, appt['id'])
    assert row['patient_name'] == 'María Real' and row['booked_name'] == 'Otra Persona'
    assert row['contact_phone'] == '3009999999' and row['record_phone'] == '3001111111'


def test_panel_does_not_flag_same_data_written_differently(client, admin, booking_setup, known_patient):
    doctor, service = booking_setup
    appt = _book(client, doctor, service, document_id=known_patient.document_id,
                 name='maría  real', phone='300 111 1111')
    row = _row(client, admin, doctor, appt['id'])
    assert row['booked_name'] is None and row['record_phone'] is None


def test_minor_contact_is_still_the_guardian(client, admin, booking_setup):
    doctor, service = booking_setup
    res = client.post(URL, json=_minor(doctor, service, phone='3005555555'))
    row = _row(client, admin, doctor, res.get_json()['data']['id'])
    assert row['contact_phone'] == '3109876543'


def test_booking_contact_is_exported_searchable_and_suppressed(client, admin, db_session, booking_setup, known_patient):
    from app.models import Appointment
    phone = f'31{int(_uid(), 16) % 10**8:08d}'
    appt = _book(client, *booking_setup, document_id=known_patient.document_id, phone=phone, email='n@x.co')
    base = f'{ADMIN}/patients/{known_patient.id}'

    exported = client.get(f'{base}/export', headers=admin).get_json()['appointments'][0]
    assert (exported['contact_phone'], exported['contact_email']) == (phone, 'n@x.co')
    found = client.get(f'{ADMIN}/patients?q={phone}', headers=admin).get_json()['data']
    assert [p['id'] for p in found] == [known_patient.id]

    res = client.post(f'{base}/anonymize', headers=admin, json={'confirm': known_patient.document_id})
    assert res.status_code == 200
    row = db_session.get(Appointment, appt['id'])
    db_session.refresh(row)
    assert (row.booked_name, row.contact_phone, row.contact_email) == (None, None, None)


@pytest.mark.parametrize('bad', [{'phone': 'abc'}, {'email': 'noescorreo'}])
def test_rejects_invalid_contact(client, booking_setup, bad):
    assert client.post(URL, json=_payload(*booking_setup, **bad)).status_code == 400


# --- Límites ---

def test_booking_horizon(client, app, booking_setup):
    from app.services.booking import last_bookable_date
    doctor, service = booking_setup
    last = last_bookable_date()
    beyond = (last + timedelta(days=1)).isoformat()
    slots = client.get(f'/api/v1/doctors/{doctor.id}/slots?date={beyond}&service_id={service.id}').get_json()
    assert slots == {'data': [], 'max_date': last.isoformat(), 'closed': None, 'holiday': None}
    assert client.post(URL, json=_payload(doctor, service, date=beyond)).status_code == 400
    assert client.post(URL, json=_payload(doctor, service, date=last.isoformat())).status_code == 201


def test_active_appointments_limit_per_patient(client, admin, booking_setup):
    doctor, service = booking_setup
    doc = f'DOC-{_uid()}'
    ids = [_book(client, doctor, service, document_id=doc, time=t)['id'] for t in ('08:00', '08:30', '09:00')]
    fourth = _payload(doctor, service, document_id=doc, time='09:30')
    assert client.post(URL, json=fourth).status_code == 422
    # Una cancelada libera cupo
    assert _set_status(client, admin, ids[0], 'cancelada').status_code == 200
    assert client.post(URL, json=fourth).status_code == 201


# --- Estados ---

def test_reactivating_checks_overlap(client, admin, db_session, booking_setup):
    doctor, service = booking_setup
    service.duration_minutes = 45
    db_session.commit()
    first = _book(client, doctor, service, time='09:00')['id']
    assert _set_status(client, admin, first, 'cancelada').status_code == 200
    second = _book(client, doctor, service, time='09:15')['id']
    assert _set_status(client, admin, first, 'confirmada').status_code == 409
    # Con la hora libre otra vez, sí se puede
    assert _set_status(client, admin, second, 'cancelada').status_code == 200
    assert _set_status(client, admin, first, 'confirmada').status_code == 200


@pytest.mark.parametrize('status', ['completada', 'no_asistio'])
def test_future_appointment_cannot_be_closed(client, admin, booking_setup, status):
    appt = _book(client, *booking_setup)
    assert _set_status(client, admin, appt['id'], status).status_code == 400


# --- Servicios y médicos ---

@pytest.mark.parametrize('bad', [
    {'duration_minutes': 0}, {'duration_minutes': -30}, {'duration_minutes': None},
    {'duration_minutes': '30'}, {'price': -1}, {'price': 'gratis'}, {'name': '   '},
])
def test_service_validation(client, admin, booking_setup, bad):
    _, service = booking_setup
    body = {'name': 'Nuevo', 'price': 10, 'duration_minutes': 30, **bad}
    assert client.post(f'{ADMIN}/services', headers=admin, json=body).status_code == 400
    assert client.put(f'{ADMIN}/services/{service.id}', headers=admin, json=bad).status_code == 400


def test_service_with_appointments_cannot_be_deleted(client, admin, booking_setup):
    doctor, service = booking_setup
    _book(client, doctor, service)
    assert client.delete(f'{ADMIN}/services/{service.id}', headers=admin).status_code == 409


def test_unused_service_can_be_deleted(client, admin, booking_setup):
    _, service = booking_setup
    assert client.delete(f'{ADMIN}/services/{service.id}', headers=admin).status_code == 200


def test_doctor_with_upcoming_appointments_cannot_be_deleted(client, admin, db_session, booking_setup):
    from app.models import Appointment
    doctor, service = booking_setup
    doctor_id = doctor.id
    appt = _book(client, doctor, service)
    # Una cita pasada no impide eliminar: se conserva sin médico
    past = Appointment(patient_id=db_session.get(Appointment, appt['id']).patient_id, service_id=service.id,
                       doctor_id=doctor_id, status='completada',
                       start_time=datetime.combine(date.today() - timedelta(days=5), time(9)))
    db_session.add(past)
    db_session.commit()
    past_id = past.id

    assert client.delete(f'{ADMIN}/doctors/{doctor_id}', headers=admin).status_code == 409
    assert _set_status(client, admin, appt['id'], 'cancelada').status_code == 200
    assert client.delete(f'{ADMIN}/doctors/{doctor_id}', headers=admin).status_code == 200
    db_session.expire_all()
    assert db_session.get(Appointment, past_id).doctor_id is None
