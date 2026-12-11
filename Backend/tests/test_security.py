"""
Tests de las correcciones de la auditoría de seguridad (docs/security-audit.md).
"""
import uuid

import pytest
from werkzeug.security import generate_password_hash


def _make_user(db_session, role):
    from app.models import User
    username = f'{role}_{uuid.uuid4().hex[:8]}'
    user = User(username=username, password_hash=generate_password_hash('pass-123'), role=role)
    db_session.add(user)
    db_session.commit()
    return username


def _login(client, username):
    res = client.post('/api/v1/auth/login', json={'username': username, 'password': 'pass-123'})
    assert res.status_code == 200
    return res.get_json()


def _auth(token):
    return {'Authorization': f'Bearer {token}'}


# --- OWASP-A01-001: autorización por rol ---

ADMIN_GET_ENDPOINTS = [
    '/api/v1/admin/dashboard/stats',
    '/api/v1/admin/posts',
    '/api/v1/admin/doctors',
    '/api/v1/admin/services',
    '/api/v1/admin/appointments',
]


@pytest.mark.parametrize('url', ADMIN_GET_ENDPOINTS)
def test_doctor_token_is_forbidden_on_admin_endpoints(client, db_session, url):
    tokens = _login(client, _make_user(db_session, 'doctor'))
    res = client.get(url, headers=_auth(tokens['access_token']))
    assert res.status_code == 403


def test_doctor_cannot_change_other_doctor_password(client, db_session):
    from app.models import User
    victim = User.query.filter_by(username=_make_user(db_session, 'doctor')).first()
    tokens = _login(client, _make_user(db_session, 'doctor'))
    res = client.put(f'/api/v1/admin/doctors/{victim.id}',
                     json={'password': 'hacked'}, headers=_auth(tokens['access_token']))
    assert res.status_code == 403


def test_doctor_cannot_use_ai_endpoints(client, db_session):
    tokens = _login(client, _make_user(db_session, 'doctor'))
    res = client.post('/api/v1/ai/seo-analyze', json={'title': 'x'}, headers=_auth(tokens['access_token']))
    assert res.status_code == 403


@pytest.mark.parametrize('url', ADMIN_GET_ENDPOINTS)
def test_admin_token_is_allowed_on_admin_endpoints(client, db_session, url):
    tokens = _login(client, _make_user(db_session, 'admin'))
    res = client.get(url, headers=_auth(tokens['access_token']))
    assert res.status_code == 200


# --- OWASP-A07-002: sesiones ---

def test_refresh_keeps_role_claim(client, db_session):
    from flask_jwt_extended import decode_token
    tokens = _login(client, _make_user(db_session, 'admin'))
    res = client.post('/api/v1/auth/refresh', headers=_auth(tokens['refresh_token']))
    assert res.status_code == 200
    assert decode_token(res.get_json()['access_token'])['role'] == 'admin'


def test_logout_revokes_access_and_refresh_tokens(client, db_session):
    tokens = _login(client, _make_user(db_session, 'admin'))
    res = client.delete('/api/v1/auth/logout', json={'refresh_token': tokens['refresh_token']},
                        headers=_auth(tokens['access_token']))
    assert res.status_code == 200

    assert client.get('/api/v1/auth/me', headers=_auth(tokens['access_token'])).status_code == 401
    assert client.post('/api/v1/auth/refresh', headers=_auth(tokens['refresh_token'])).status_code == 401


def test_logout_ignores_refresh_token_of_other_user(client, db_session):
    mine = _login(client, _make_user(db_session, 'admin'))
    other = _login(client, _make_user(db_session, 'admin'))
    client.delete('/api/v1/auth/logout', json={'refresh_token': other['refresh_token']},
                  headers=_auth(mine['access_token']))
    assert client.post('/api/v1/auth/refresh', headers=_auth(other['refresh_token'])).status_code == 200


# --- OWASP-A05-001: XSS en el blog ---

def test_post_content_is_sanitized(client, db_session):
    tokens = _login(client, _make_user(db_session, 'admin'))
    payload = '<p onclick="steal()">Hola</p><script>alert(1)</script><a href="javascript:x()">l</a>'
    res = client.post('/api/v1/admin/posts', headers=_auth(tokens['access_token']), json={
        'title': 'XSS', 'slug': f'xss-{uuid.uuid4().hex[:6]}', 'content': payload,
    })
    assert res.status_code == 201
    content = res.get_json()['data']['content']
    assert '<script' not in content
    assert 'onclick' not in content
    assert 'javascript:' not in content
    assert 'Hola' in content


def test_legacy_unsanitized_content_is_cleaned_on_read(client, db_session):
    from app.models import BlogPost
    slug = f'legacy-{uuid.uuid4().hex[:6]}'
    db_session.add(BlogPost(title='t', slug=slug, content='<img src=x onerror=alert(1)>', is_published=True))
    db_session.commit()
    content = client.get(f'/api/v1/blog/posts/{slug}').get_json()['data']['content']
    assert 'onerror' not in content


# --- OWASP-A10-001: cuerpo vacío no provoca 500 ---

def test_admin_post_without_body_returns_400(client, db_session):
    tokens = _login(client, _make_user(db_session, 'admin'))
    res = client.post('/api/v1/admin/posts', data='', headers=_auth(tokens['access_token']))
    assert res.status_code == 400


def test_login_without_body_returns_400(client):
    assert client.post('/api/v1/auth/login', data='not json').status_code == 400


# --- OWASP-A04-001 / A02-001: configuración de producción ---

def test_production_refuses_to_start_without_secrets(monkeypatch):
    from app import create_app
    from app.config import ProductionConfig
    monkeypatch.setattr(ProductionConfig, 'SECRET_KEY', None)
    monkeypatch.setattr(ProductionConfig, 'JWT_SECRET_KEY', None)
    with pytest.raises(RuntimeError, match='SECRET_KEY'):
        create_app('production')


def test_default_config_is_production():
    from app.config import config, ProductionConfig
    assert config['default'] is ProductionConfig
