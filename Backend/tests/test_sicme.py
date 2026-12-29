"""Control del paso manual de citas a SICME."""
from datetime import datetime, timedelta

import pytest

from tests.test_booking_audit import ADMIN, _book, _row, _set_status, admin  # noqa: F401
from tests.test_habeas_data import _minor
from tests.test_phase2 import booking_setup  # noqa: F401


def _mark(client, admin, row, **overrides):
    seen = {k: row[k] for k in ('start_time', 'doctor_id', 'status')}
    return client.post(f"{ADMIN}/appointments/{row['id']}/sicme", headers=admin, json={**seen, **overrides})


def _pending(client, admin, doctor):
    res = client.get(f'{ADMIN}/appointments?doctor_id={doctor.id}&sicme=pendientes', headers=admin)
    return {r['id']: r['sicme_action'] for r in res.get_json()['data']}


def test_requires_admin(client):
    assert client.post(f'{ADMIN}/appointments/1/sicme', json={}).status_code == 401


def test_register_move_and_cancel(client, admin, booking_setup):
    doctor, service = booking_setup
    appt_id = _book(client, doctor, service)['id']
    assert _pending(client, admin, doctor) == {appt_id: 'registrar'}

    row = _row(client, admin, doctor, appt_id)
    assert _mark(client, admin, row).status_code == 200
    assert _pending(client, admin, doctor) == {}
    # Confirmarla no cambia nada en SICME
    assert _set_status(client, admin, appt_id, 'confirmada').status_code == 200
    assert _pending(client, admin, doctor) == {}

    res = client.post(f'{ADMIN}/appointments/{appt_id}/reschedule', headers=admin,
                      json={'date': row['start_time'][:10], 'time': '10:00'})
    assert res.status_code == 200, res.get_json()
    assert _pending(client, admin, doctor) == {appt_id: 'mover'}
    moved = _row(client, admin, doctor, appt_id)
    assert moved['sicme_start_time'] == row['start_time']  # la hora que hay que buscar allá
    assert _mark(client, admin, moved).status_code == 200
    assert _pending(client, admin, doctor) == {}

    _set_status(client, admin, appt_id, 'cancelada')
    assert _pending(client, admin, doctor) == {appt_id: 'cancelar'}
    assert _mark(client, admin, _row(client, admin, doctor, appt_id)).status_code == 200
    assert _pending(client, admin, doctor) == {}
    # Reactivada, hay que volver a registrarla
    _set_status(client, admin, appt_id, 'confirmada')
    assert _pending(client, admin, doctor) == {appt_id: 'registrar'}


def test_cancelled_before_registering_is_not_pending(client, admin, booking_setup):
    doctor, service = booking_setup
    appt_id = _book(client, doctor, service)['id']
    _set_status(client, admin, appt_id, 'cancelada')
    assert _pending(client, admin, doctor) == {}


@pytest.mark.parametrize('stale', [{'start_time': '2020-01-01T09:00:00'}, {'doctor_id': 0}, {'status': 'confirmada'}])
def test_stale_screen_is_rejected(client, admin, booking_setup, stale):
    doctor, service = booking_setup
    row = _row(client, admin, doctor, _book(client, doctor, service)['id'])
    assert _mark(client, admin, row, **stale).status_code == 409
    assert _pending(client, admin, doctor) == {row['id']: 'registrar'}


def test_undo(client, admin, booking_setup):
    doctor, service = booking_setup
    row = _row(client, admin, doctor, _book(client, doctor, service)['id'])
    _mark(client, admin, row)
    assert _mark(client, admin, row, undo=True).status_code == 200
    assert _pending(client, admin, doctor) == {row['id']: 'registrar'}


def test_past_appointments_are_not_pending(client, admin, booking_setup, db_session):
    from app.models import Appointment
    doctor, service = booking_setup
    appt_id = _book(client, doctor, service)['id']
    db_session.get(Appointment, appt_id).start_time = datetime.now() - timedelta(days=3)
    db_session.commit()
    assert _pending(client, admin, doctor) == {}
    assert _row(client, admin, doctor, appt_id)['sicme_action'] is None


def test_minor_shows_guardian_document(client, admin, booking_setup):
    doctor, service = booking_setup
    res = client.post('/api/v1/appointments', json=_minor(doctor, service))
    assert res.status_code == 201
    row = _row(client, admin, doctor, res.get_json()['data']['id'])
    assert row['contact_document'] and row['contact_phone']
