"""Citas que registra el consultorio desde el panel (fase 0 del plan del chatbot)."""
from datetime import date, timedelta

import pytest

from tests.test_booking_audit import ADMIN, _row, admin  # noqa: F401
from tests.test_habeas_data import _minor
from tests.test_phase2 import _payload, booking_setup  # noqa: F401

URL = f'{ADMIN}/appointments'


def _phone(payload, channel='telefono'):
    return {**payload, 'consent': {**payload['consent'], 'channel': channel}}


def _from_sicme(doctor, service, **overrides):
    payload = _payload(doctor, service, from_sicme=True, phone='', **overrides)
    del payload['consent']
    return payload


def _consents(appt_id):
    from app.models import ConsentRecord
    return ConsentRecord.query.filter_by(appointment_id=appt_id).all()


def test_requires_admin(client, booking_setup):
    assert client.post(URL, json=_phone(_payload(*booking_setup))).status_code == 401
    assert client.get(f'{ADMIN}/doctors/{booking_setup[0].id}/slots').status_code == 401


@pytest.mark.parametrize('channel', ['telefono', 'presencial'])
def test_staff_booking_is_confirmed_and_records_who_took_the_consent(client, admin, booking_setup, channel):
    from flask_jwt_extended import decode_token
    doctor, service = booking_setup
    res = client.post(URL, headers=admin, json=_phone(_payload(doctor, service), channel))
    assert res.status_code == 201, res.get_json()
    appt_id = res.get_json()['data']['id']
    row = _row(client, admin, doctor, appt_id)
    assert (row['status'], row['sicme_action']) == ('confirmada', 'registrar')

    consent, = _consents(appt_id)
    actor = int(decode_token(admin['Authorization'].split()[1])['sub'])
    assert (consent.channel, consent.recorded_by_id) == (channel, actor)
    assert consent.ip_hash is None and consent.user_agent is None
    assert consent.scope_reminders is False


@pytest.mark.parametrize('channel', [None, 'web', 'otro'])
def test_channel_is_required(client, admin, booking_setup, channel):
    res = client.post(URL, headers=admin, json=_phone(_payload(*booking_setup), channel))
    assert res.status_code == 400


def test_consent_is_required(client, admin, booking_setup):
    payload = _phone(_payload(*booking_setup))
    payload['consent']['sensitive'] = False
    assert client.post(URL, headers=admin, json=payload).status_code == 400


def test_web_booking_cannot_choose_the_channel(client, booking_setup):
    res = client.post('/api/v1/appointments', json=_phone(_payload(*booking_setup)))
    consent, = _consents(res.get_json()['data']['id'])
    assert (consent.channel, consent.recorded_by_id) == ('web', None)


def test_public_booking_ignores_from_sicme(client, booking_setup):
    assert client.post('/api/v1/appointments', json=_from_sicme(*booking_setup)).status_code == 400


def test_minor_needs_guardian(client, admin, booking_setup):
    assert client.post(URL, headers=admin, json=_phone(_minor(*booking_setup, guardian=None))).status_code == 400
    res = client.post(URL, headers=admin, json=_phone(_minor(*booking_setup)))
    assert res.status_code == 201
    consent, = _consents(res.get_json()['data']['id'])
    assert consent.granted_by == 'representante' and consent.guardian is not None


def test_no_online_limits(client, admin, booking_setup, app):
    """Ni tope de citas por documento ni de antelación."""
    far = (date.today() + timedelta(days=app.config['BOOKING_MAX_DAYS_AHEAD'] + 10)).isoformat()
    for time in ('08:00', '08:30', '09:00', '09:30', '10:00'):
        payload = _phone(_payload(*booking_setup, document_id='DOC-MUCHAS', date=far, time=time))
        assert client.post(URL, headers=admin, json=payload).status_code == 201


@pytest.mark.parametrize('overrides, status', [
    ({'time': '20:00'}, 409),
    ({'date': '2020-01-01'}, 400),
    ({'doctor_id': 999999}, 404),
    ({'service_id': 999999}, 404),
])
def test_invalid_target(client, admin, booking_setup, overrides, status):
    res = client.post(URL, headers=admin, json=_phone(_payload(*booking_setup, **overrides)))
    assert res.status_code == status


def test_taken_slot_is_rejected(client, admin, booking_setup):
    assert client.post(URL, headers=admin, json=_phone(_payload(*booking_setup))).status_code == 201
    assert client.post(URL, headers=admin, json=_phone(_payload(*booking_setup))).status_code == 409


def test_slots_reach_beyond_the_online_limit(client, admin, booking_setup, app):
    doctor, service = booking_setup
    far = (date.today() + timedelta(days=app.config['BOOKING_MAX_DAYS_AHEAD'] + 10)).isoformat()
    url = f'{ADMIN}/doctors/{doctor.id}/slots?service_id={service.id}'
    assert '09:00' in client.get(f'{url}&date={far}', headers=admin).get_json()['data']
    assert client.get(f'{url}&date=mal', headers=admin).status_code == 400
    assert client.get(f'{ADMIN}/doctors/{doctor.id}/slots?date={far}', headers=admin).status_code == 404


def test_from_sicme_blocks_the_slot_without_inventing_consent(client, admin, booking_setup):
    doctor, service = booking_setup
    payload = _from_sicme(doctor, service)
    res = client.post(URL, headers=admin, json=payload)
    assert res.status_code == 201, res.get_json()
    appt_id = res.get_json()['data']['id']
    assert _consents(appt_id) == []
    row = _row(client, admin, doctor, appt_id)
    assert row['sicme_action'] is None and row['sicme_start_time'] == row['start_time']
    slots = client.get(f"/api/v1/doctors/{doctor.id}/slots?service_id={service.id}&date={payload['date']}")
    assert '09:00' not in slots.get_json()['data']


def test_from_sicme_outside_web_hours_but_never_overlapping(client, admin, booking_setup):
    ok = _from_sicme(*booking_setup, time='18:10')
    assert client.post(URL, headers=admin, json=ok).status_code == 201
    crossed = _from_sicme(*booking_setup, time='18:20')
    assert client.post(URL, headers=admin, json=crossed).status_code == 409


def test_from_sicme_minor_without_guardian(client, admin, booking_setup):
    doctor, service = booking_setup
    res = client.post(URL, headers=admin, json=_from_sicme(doctor, service, age=7, is_minor=True))
    assert res.status_code == 201
    assert _row(client, admin, doctor, res.get_json()['data']['id'])['is_minor'] is True


def test_patient_file_shows_the_channel(client, admin, booking_setup, db_session):
    from app.models import Appointment
    res = client.post(URL, headers=admin, json=_phone(_payload(*booking_setup)))
    patient_id = db_session.get(Appointment, res.get_json()['data']['id']).patient_id
    file = client.get(f'{ADMIN}/patients/{patient_id}', headers=admin).get_json()['data']
    assert file['consents'][0]['channel_label'] == 'Por teléfono'
