"""
Fase E del plan de habeas data: supresión por plazo de conservación
(`flask purge-personal-data`) y limpieza de tokens revocados caducados.
"""
from datetime import date, datetime, timedelta, timezone

import pytest

from tests.test_phase2 import _uid


@pytest.fixture
def service(db_session):
    from app.models import Service

    s = Service(name=f'Consulta {_uid()}', duration_minutes=30, price=50.0)
    db_session.add(s)
    db_session.commit()
    return s


def _patient(db_session, created_days_ago=0, **fields):
    from app.models import Patient

    p = Patient(
        name=fields.pop('name', 'Paciente Antiguo'), document_id=f'RET-{_uid()}',
        phone='3001112233', email='antiguo@correo.co', age=fields.pop('age', 40),
        created_at=datetime.now(timezone.utc) - timedelta(days=created_days_ago), **fields,
    )
    db_session.add(p)
    db_session.flush()
    return p


def _appointment(db_session, patient, service, days_from_today, status='completada', minute=0):
    from app.models import Appointment

    start = datetime.combine(date.today() + timedelta(days=days_from_today), datetime.min.time())
    a = Appointment(patient_id=patient.id, service_id=service.id, status=status,
                    start_time=start.replace(hour=7, minute=minute))
    db_session.add(a)
    db_session.flush()
    return a


def _expired_ids(months=24):
    from app.services.retention import expired_patients
    patients, _ = expired_patients(months)
    return {p.id for p in patients}


# --- Cálculo del plazo ---

def test_subtract_months_clamps_to_last_day():
    from app.services.retention import subtract_months
    assert subtract_months(date(2026, 3, 31), 1) == date(2026, 2, 28)
    assert subtract_months(date(2028, 3, 31), 1) == date(2028, 2, 29)
    assert subtract_months(date(2026, 12, 11), 24) == date(2024, 12, 11)
    assert subtract_months(date(2026, 1, 15), 13) == date(2024, 12, 15)


def test_expired_patients_selection(db_session, service):
    old = _patient(db_session, created_days_ago=1000)
    _appointment(db_session, old, service, -900)
    recent = _patient(db_session, created_days_ago=1000)
    _appointment(db_session, recent, service, -900, minute=1)
    _appointment(db_session, recent, service, -30, minute=2)
    future = _patient(db_session, created_days_ago=1000)
    _appointment(db_session, future, service, 10, status='confirmada', minute=3)
    never_booked_old = _patient(db_session, created_days_ago=1000)
    never_booked_new = _patient(db_session, created_days_ago=10)
    already = _patient(db_session, created_days_ago=1000, anonymized_at=datetime.now(timezone.utc))
    db_session.commit()

    ids = _expired_ids(24)
    assert old.id in ids
    assert never_booked_old.id in ids
    assert recent.id not in ids
    assert future.id not in ids
    assert never_booked_new.id not in ids
    assert already.id not in ids
    # Con un plazo de 1 mes, la cita de hace 30 días puede caer a uno u otro lado
    # según el mes; con 2 meses sigue dentro del plazo
    assert recent.id not in _expired_ids(2)


def test_open_data_request_blocks_purge(db_session, service):
    from app.models import DataRequest

    patient = _patient(db_session, created_days_ago=1000)
    _appointment(db_session, patient, service, -900, minute=4)
    req = DataRequest(type='consulta', requester_name='X', requester_document='1',
                      acting_as='titular', contact_channel='email', contact_value='x@x.co',
                      policy_version='test-v1', patient_id=patient.id, due_date=date.today())
    db_session.add(req)
    db_session.commit()
    assert patient.id not in _expired_ids()

    req.status = 'respondida'
    db_session.commit()
    assert patient.id in _expired_ids()


# --- Comando ---

def test_purge_command_dry_run_changes_nothing(app, db_session, service):
    patient = _patient(db_session, created_days_ago=1000)
    _appointment(db_session, patient, service, -900, minute=5)
    db_session.commit()

    result = app.test_cli_runner().invoke(args=['purge-personal-data', '--dry-run'])
    assert result.exit_code == 0, result.output
    assert 'simulación' in result.output
    db_session.refresh(patient)
    assert patient.anonymized_at is None
    assert patient.name == 'Paciente Antiguo'


def test_purge_command_anonymizes_expired_patient(app, db_session, service, caplog):
    from app.models import ConsentRecord, LegalGuardian, RevokedToken

    patient = _patient(db_session, created_days_ago=1000, age=8)
    appt = _appointment(db_session, patient, service, -900, minute=6)
    guardian = LegalGuardian(appointment_id=appt.id, full_name='Madre Antigua', document_type='CC',
                             document_number=f'7{_uid()[:6]}', relationship='madre',
                             phone='3109998877', email='madre@correo.co')
    consent = ConsentRecord(patient_id=patient.id, appointment_id=appt.id, policy_version='test-v1',
                            scope_general=True, scope_sensitive=True, granted_by='representante',
                            text_hash='0' * 64, ip_hash='abc', user_agent='ua')
    keeper = _patient(db_session, created_days_ago=5, name='Paciente Reciente')
    now = datetime.now(timezone.utc)
    expired_jti, live_jti = _uid(), _uid()
    db_session.add_all([
        guardian, consent,
        RevokedToken(jti=expired_jti, token_type='access', expires_at=now - timedelta(days=1)),
        RevokedToken(jti=live_jti, token_type='refresh', expires_at=now + timedelta(days=1)),
    ])
    db_session.commit()
    document = patient.document_id

    with caplog.at_level('INFO', logger='audit'):
        result = app.test_cli_runner().invoke(args=['purge-personal-data'])
    assert result.exit_code == 0, result.output
    assert 'Pacientes anonimizados' in result.output

    db_session.expire_all()
    assert patient.anonymized_at is not None
    assert patient.name == 'Paciente suprimido'
    assert patient.document_id == f'SUPRIMIDO-{patient.id}'
    assert patient.phone is None and patient.email is None
    assert guardian.full_name == 'Responsable suprimido'
    assert guardian.phone == '' and guardian.email is None
    assert consent.revoked_at is not None and consent.ip_hash is None and consent.user_agent is None
    assert appt.status == 'completada'  # la cita pasada se conserva para estadística
    assert keeper.anonymized_at is None
    assert not RevokedToken.query.filter_by(jti=expired_jti).first()
    assert RevokedToken.query.filter_by(jti=live_jti).first()

    log = caplog.text
    assert f'action=patient.retention_purge actor=None patient_id={patient.id}' in log
    assert document not in log and 'Madre Antigua' not in log


def test_purge_command_rejects_invalid_months(app):
    result = app.test_cli_runner().invoke(args=['purge-personal-data', '--months', '0'])
    assert result.exit_code != 0
    assert 'al menos 1 mes' in result.output
