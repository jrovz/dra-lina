"""Agenda real: festivos, fechas bloqueadas, varias franjas por día y reprogramación."""
from datetime import date, datetime, time, timedelta

import pytest

from app.services.business_days import holiday_name
from tests.test_booking_audit import ADMIN, URL, _book, _set_status, admin  # noqa: F401
from tests.test_phase2 import _payload, _uid, booking_setup  # noqa: F401


def _next_holiday():
    from app.services.booking import clinic_now
    day = clinic_now().date() + timedelta(days=1)
    while not holiday_name(day):
        day += timedelta(days=1)
    return day


def _slots(client, doctor, service, day):
    return client.get(f'/api/v1/doctors/{doctor.id}/slots?date={day}&service_id={service.id}').get_json()


def _in(days):
    return (date.today() + timedelta(days=days)).isoformat()


def _reschedule(client, admin, appt_id, **body):
    return client.post(f'{ADMIN}/appointments/{appt_id}/reschedule', headers=admin, json=body)


def _block(client, admin, **body):
    return client.post(f'{ADMIN}/schedule-blocks', headers=admin, json=body)


# --- Festivos ---

def test_holidays_are_closed_unless_the_doctor_works_them(client, app, db_session, booking_setup, monkeypatch):
    monkeypatch.setitem(app.config, 'BOOKING_MAX_DAYS_AHEAD', 366)  # el próximo festivo puede estar lejos
    doctor, service = booking_setup
    day = _next_holiday()
    assert _slots(client, doctor, service, day)['data']  # el médico de prueba atiende en festivo

    doctor.doctor_profile.works_holidays = False
    db_session.commit()
    closed = _slots(client, doctor, service, day)
    assert closed['data'] == [] and closed['closed'] == 'festivo' and closed['holiday'] == holiday_name(day)
    assert client.post(URL, json=_payload(doctor, service, date=day.isoformat())).status_code == 409


def test_works_holidays_is_saved_with_the_schedule(client, admin, booking_setup):
    doctor, _ = booking_setup
    url = f'{ADMIN}/doctors/{doctor.id}/schedule'
    assert client.put(url, headers=admin, json={'days': [], 'works_holidays': False}).status_code == 200
    assert client.get(url, headers=admin).get_json()['data']['works_holidays'] is False
    assert client.put(url, headers=admin, json={'days': [], 'works_holidays': 'no'}).status_code == 400


# --- Franjas ---

def test_several_ranges_leave_the_break_free(client, admin, booking_setup):
    doctor, service = booking_setup
    ranges = [{'start_time': '14:00', 'end_time': '15:00'}, {'start_time': '08:00', 'end_time': '09:00'}]
    res = client.put(f'{ADMIN}/doctors/{doctor.id}/schedule', headers=admin, json={
        'days': [{'day_of_week': d, 'is_active': True, 'ranges': ranges} for d in range(7)]})
    assert res.status_code == 200
    assert _slots(client, doctor, service, _in(1))['data'] == ['08:00', '08:15', '08:30', '14:00', '14:15', '14:30']
    assert client.post(URL, json=_payload(doctor, service, time='08:45')).status_code == 409
    assert client.post(URL, json=_payload(doctor, service, time='14:30')).status_code == 201


def test_invalid_range_does_not_change_anything(client, admin, booking_setup):
    doctor, _ = booking_setup
    url = f'{ADMIN}/doctors/{doctor.id}/schedule'
    before = client.get(url, headers=admin).get_json()
    good = {'day_of_week': 0, 'is_active': True, 'ranges': [{'start_time': '10:00', 'end_time': '11:00'}]}
    bad = {'day_of_week': 1, 'is_active': True, 'ranges': [{'start_time': '12:00', 'end_time': '11:00'}]}
    assert client.put(url, headers=admin, json={'days': [good, bad]}).status_code == 400
    assert client.get(url, headers=admin).get_json() == before


def test_appointment_starting_before_the_range_blocks_it(client, db_session, booking_setup):
    from app.models import Appointment, Patient
    doctor, service = booking_setup
    patient = Patient(name='P', document_id=_uid(), phone='3001234567', age=30)
    db_session.add(Appointment(patient=patient, service_id=service.id, doctor_id=doctor.id,
                               start_time=datetime.combine(date.today() + timedelta(days=1), time(7, 45))))
    db_session.commit()
    assert _slots(client, doctor, service, _in(1))['data'][0] == '08:15'


# --- Fechas bloqueadas ---

def test_block_closes_dates_for_one_doctor_and_can_be_removed(client, admin, booking_setup):
    doctor, service = booking_setup
    appt = _book(client, doctor, service, date=_in(3))
    res = _block(client, admin, doctor_id=doctor.id, start_date=_in(2), end_date=_in(4), reason='Vacaciones privadas')
    assert res.status_code == 201
    block = res.get_json()['data']
    assert block['active_appointments'] == 1  # avisa de la cita que ya había

    closed = _slots(client, doctor, service, _in(3))
    assert closed['data'] == [] and closed['closed'] == 'bloqueo'
    assert 'Vacaciones' not in str(closed)  # el motivo es interno
    assert _slots(client, doctor, service, _in(5))['data']
    assert client.post(URL, json=_payload(doctor, service, date=_in(2))).status_code == 409

    assert _set_status(client, admin, appt['id'], 'cancelada').status_code == 200
    listed = client.get(f'{ADMIN}/schedule-blocks', headers=admin).get_json()['data']
    assert next(b for b in listed if b['id'] == block['id'])['active_appointments'] == 0
    assert client.delete(f"{ADMIN}/schedule-blocks/{block['id']}", headers=admin).status_code == 200
    assert _slots(client, doctor, service, _in(3))['data']


def test_block_without_doctor_closes_the_whole_office(client, admin, booking_setup):
    doctor, service = booking_setup
    block = _block(client, admin, start_date=_in(6), end_date=_in(6)).get_json()['data']
    assert block['doctor_name'] is None
    assert _slots(client, doctor, service, _in(6))['closed'] == 'bloqueo'
    client.delete(f"{ADMIN}/schedule-blocks/{block['id']}", headers=admin)


@pytest.mark.parametrize('body,status', [
    ({'start_date': _in(5), 'end_date': _in(4)}, 400),
    ({'start_date': _in(-5), 'end_date': _in(-4)}, 400),
    ({'start_date': 'mañana', 'end_date': _in(4)}, 400),
    ({'start_date': _in(1)}, 400),
    ({'start_date': _in(1), 'end_date': _in(900)}, 400),
    ({'start_date': _in(1), 'end_date': _in(1), 'reason': 'x' * 101}, 400),
    ({'start_date': _in(1), 'end_date': _in(1), 'doctor_id': 999999}, 404),
])
def test_block_validation(client, admin, body, status):
    assert _block(client, admin, **body).status_code == status


def test_deleting_a_doctor_removes_their_blocks(client, admin, booking_setup):
    from app.models import ScheduleBlock
    doctor_id = booking_setup[0].id
    _block(client, admin, doctor_id=doctor_id, start_date=_in(1), end_date=_in(1))
    assert client.delete(f'{ADMIN}/doctors/{doctor_id}', headers=admin).status_code == 200
    assert ScheduleBlock.query.filter_by(doctor_id=doctor_id).count() == 0


# --- Reprogramar ---

def test_reschedule_moves_the_appointment_and_frees_the_old_time(client, admin, booking_setup):
    doctor, service = booking_setup
    appt = _book(client, doctor, service, time='09:00')
    _set_status(client, admin, appt['id'], 'confirmada')
    res = _reschedule(client, admin, appt['id'], date=_in(2), time='10:00')
    assert res.status_code == 200, res.get_json()
    data = res.get_json()['data']
    assert data['start_time'] == f'{_in(2)}T10:00:00' and data['status'] == 'confirmada'
    assert '09:00' in _slots(client, doctor, service, _in(1))['data']
    assert '10:00' not in _slots(client, doctor, service, _in(2))['data']


def test_reschedule_does_not_collide_with_itself_but_does_with_others(client, admin, booking_setup):
    doctor, service = booking_setup
    appt = _book(client, doctor, service, time='09:00')
    _book(client, doctor, service, time='10:00')
    offered = client.get(f"{ADMIN}/appointments/{appt['id']}/slots?date={_in(1)}", headers=admin).get_json()['data']
    assert '09:15' in offered and '09:00' not in offered and '10:00' not in offered and '09:45' not in offered
    assert _reschedule(client, admin, appt['id'], date=_in(1), time='10:00').status_code == 409
    assert _reschedule(client, admin, appt['id'], date=_in(1), time='09:00').status_code == 400
    assert _reschedule(client, admin, appt['id'], date=_in(1), time='09:15').status_code == 200


def test_reschedule_to_another_doctor_and_past_the_online_limit(client, admin, db_session, booking_setup):
    from app.models import DoctorProfile, User, WorkSchedule
    doctor, service = booking_setup
    other = User(username=f'dr_{_uid()}', password_hash='x', role='doctor')
    db_session.add(other)
    db_session.flush()
    db_session.add(DoctorProfile(user_id=other.id, name='Otro', specialty='x', works_holidays=True))
    db_session.add_all([WorkSchedule(doctor_id=other.id, day_of_week=d, start_time=time(8), end_time=time(9))
                        for d in range(7)])
    db_session.commit()
    appt = _book(client, doctor, service)
    res = _reschedule(client, admin, appt['id'], date=_in(120), time='08:00', doctor_id=other.id)
    assert res.status_code == 200 and res.get_json()['data']['doctor_id'] == other.id


def test_reschedule_rules(client, admin, booking_setup):
    doctor, service = booking_setup
    appt_id = _book(client, doctor, service)['id']
    assert client.post(f'{ADMIN}/appointments/{appt_id}/reschedule', json={}).status_code == 401
    assert _reschedule(client, admin, appt_id).status_code == 400
    assert _reschedule(client, admin, appt_id, date=_in(-1), time='09:00').status_code == 409
    assert _reschedule(client, admin, appt_id, date=_in(1), time='20:00').status_code == 409
    assert _reschedule(client, admin, appt_id, date=_in(1), time='10:00', doctor_id=999999).status_code == 404
    _set_status(client, admin, appt_id, 'cancelada')
    assert _reschedule(client, admin, appt_id, date=_in(1), time='10:00').status_code == 409
    assert client.get(f'{ADMIN}/appointments/{appt_id}/slots?date={_in(1)}', headers=admin).status_code == 409
