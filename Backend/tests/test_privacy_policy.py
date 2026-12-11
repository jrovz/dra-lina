"""
Tests de la fase A del plan de habeas data: la política de tratamiento publicada.
"""
import json

URL = '/api/v1/privacy/policy'


def _policy(client):
    res = client.get(URL)
    assert res.status_code == 200
    return res.get_json()['data']


def _text(policy):
    return json.dumps(policy['sections'], ensure_ascii=False)


def test_policy_version_matches_consent_version(client):
    """La página muestra la misma versión que se registra en cada autorización."""
    policy = _policy(client)
    consent = client.get('/api/v1/privacy/consent').get_json()['data']
    assert policy['version'] == consent['policy_version'] == 'test-v1'
    assert policy['is_draft'] is False


def test_policy_has_required_sections(client):
    ids = [s['id'] for s in _policy(client)['sections']]
    for required in ('responsable', 'datos', 'finalidades', 'sensibles', 'menores', 'derechos',
                     'procedimiento', 'seguridad', 'encargados', 'conservacion', 'cambios'):
        assert required in ids


def test_missing_controller_data_is_flagged(client, app, monkeypatch):
    for key in ('PRIVACY_CONTROLLER_DOCUMENT', 'PRIVACY_CONTACT_EMAIL', 'PRIVACY_CONTACT_PHONE',
                'PRIVACY_HOSTING_PROVIDER', 'PRIVACY_EFFECTIVE_DATE'):
        monkeypatch.setitem(app.config, key, '')
    policy = _policy(client)
    assert set(policy['missing']) == {'document', 'email', 'phone', 'hosting_provider', 'effective_date'}
    assert policy['controller']['email'] == 'pendiente'
    assert policy['effective_date'] is None


def test_configured_controller_data_and_rules_appear(client, app, monkeypatch):
    monkeypatch.setitem(app.config, 'PRIVACY_CONTROLLER_DOCUMENT', 'CC 1.234.567')
    monkeypatch.setitem(app.config, 'PRIVACY_CONTACT_EMAIL', 'datos@consultorio.test')
    monkeypatch.setitem(app.config, 'PRIVACY_CONTACT_PHONE', '3000000000')
    monkeypatch.setitem(app.config, 'PRIVACY_HOSTING_PROVIDER', 'Proveedor X (Colombia)')
    monkeypatch.setitem(app.config, 'PRIVACY_EFFECTIVE_DATE', '2027-01-15')
    monkeypatch.setitem(app.config, 'PATIENT_RETENTION_MONTHS', 36)
    policy = _policy(client)
    assert policy['missing'] == []
    assert policy['effective_date'] == '2027-01-15'
    text = _text(policy)
    for value in ('CC 1.234.567', 'datos@consultorio.test', '3000000000', 'Proveedor X (Colombia)',
                  '36 meses', '10 días hábiles', '15 días hábiles'):
        assert value in text
    assert 'pendiente' not in text


def test_draft_version_is_marked(client, app, monkeypatch):
    monkeypatch.setitem(app.config, 'PRIVACY_POLICY_VERSION', '2026-12-borrador')
    assert _policy(client)['is_draft'] is True


def test_content_hash_changes_with_text(client, app, monkeypatch):
    first = _policy(client)['content_hash']
    assert first == _policy(client)['content_hash'] and len(first) == 64
    monkeypatch.setitem(app.config, 'PATIENT_RETENTION_MONTHS', 12)
    assert _policy(client)['content_hash'] != first


def test_policy_states_log_and_backup_retention(client, app, monkeypatch):
    monkeypatch.setitem(app.config, 'LOG_RETENTION_DAYS', 60)
    monkeypatch.setitem(app.config, 'BACKUP_RETENTION_DAYS', 21)
    text = _text(_policy(client))
    assert 'se borran a los 60 días' in text
    assert 'copias de seguridad se borran a los 21 días' in text
