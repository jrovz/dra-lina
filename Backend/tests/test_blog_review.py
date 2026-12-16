"""
Artículos del blog: carga en el editor (C1) y revisión humana antes de publicar (C5).
Ver docs/auditoria-agente-ia.md.
"""
import logging
import uuid

from werkzeug.security import generate_password_hash


def _token(client, db_session, role='admin'):
    from app.models import User
    username = f'{role}_{uuid.uuid4().hex[:8]}'
    db_session.add(User(username=username, password_hash=generate_password_hash('pass-123'), role=role))
    db_session.commit()
    res = client.post('/api/v1/auth/login', json={'username': username, 'password': 'pass-123'})
    return username, {'Authorization': f"Bearer {res.get_json()['access_token']}"}


def _create(client, headers, **extra):
    body = {'title': 'Control prenatal', 'content': '<p>Texto</p>', **extra}
    return client.post('/api/v1/admin/posts', json=body, headers=headers)


def _is_public(client, post_id):
    return client.get(f'/api/v1/blog/posts/{post_id}').status_code == 200


# --- C5: borrador por defecto y aprobación obligatoria ---

def test_new_post_is_draft_by_default(client, db_session):
    _, headers = _token(client, db_session)
    res = _create(client, headers)
    assert res.status_code == 201
    data = res.get_json()['data']
    assert data['is_published'] is False
    assert data['reviewed_at'] is None
    assert not _is_public(client, data['id'])


def test_publish_on_create_requires_review(client, db_session):
    _, headers = _token(client, db_session)
    res = _create(client, headers, is_published=True)
    assert res.status_code == 400
    assert 'revisó' in res.get_json()['error']

    # Un valor "verdadero" que no sea exactamente true no cuenta como confirmación
    assert _create(client, headers, is_published=True, review_confirmed='yes').status_code == 400


def test_publish_with_review_records_reviewer(client, db_session, caplog):
    username, headers = _token(client, db_session)
    with caplog.at_level(logging.INFO, logger='audit'):
        res = _create(client, headers, is_published=True, review_confirmed=True)
    assert res.status_code == 201
    data = res.get_json()['data']
    assert data['is_published'] is True
    assert data['reviewed_by'] == username
    assert data['reviewed_at']
    assert _is_public(client, data['id'])
    assert any('action=post.publish' in r.getMessage() for r in caplog.records)


def test_publishing_a_draft_requires_review(client, db_session):
    username, headers = _token(client, db_session)
    post_id = _create(client, headers).get_json()['data']['id']

    res = client.put(f'/api/v1/admin/posts/{post_id}', json={'is_published': True}, headers=headers)
    assert res.status_code == 400
    assert not _is_public(client, post_id)

    res = client.put(f'/api/v1/admin/posts/{post_id}',
                     json={'is_published': True, 'review_confirmed': True}, headers=headers)
    assert res.status_code == 200
    assert res.get_json()['data']['reviewed_by'] == username
    assert _is_public(client, post_id)


def test_editing_a_published_post_requires_review_again(client, db_session):
    _, headers = _token(client, db_session)
    post_id = _create(client, headers, is_published=True, review_confirmed=True).get_json()['data']['id']

    # Sin enviar is_published: el artículo seguiría publicado, así que se exige la confirmación
    res = client.put(f'/api/v1/admin/posts/{post_id}', json={'content': '<p>Cambio sin revisar</p>'},
                     headers=headers)
    assert res.status_code == 400
    public = client.get(f'/api/v1/blog/posts/{post_id}').get_json()['data']
    assert 'Cambio sin revisar' not in public['content']

    res = client.put(f'/api/v1/admin/posts/{post_id}',
                     json={'content': '<p>Cambio revisado</p>', 'review_confirmed': True}, headers=headers)
    assert res.status_code == 200
    assert 'Cambio revisado' in res.get_json()['data']['content']


def test_is_published_must_be_boolean(client, db_session):
    _, headers = _token(client, db_session)
    assert _create(client, headers, is_published='true').status_code == 400
    post_id = _create(client, headers, is_published=True, review_confirmed=True).get_json()['data']['id']
    res = client.put(f'/api/v1/admin/posts/{post_id}', json={'is_published': 1}, headers=headers)
    assert res.status_code == 400
    assert _is_public(client, post_id)


def test_public_post_does_not_expose_reviewer(client, db_session):
    _, headers = _token(client, db_session)
    post_id = _create(client, headers, is_published=True, review_confirmed=True).get_json()['data']['id']
    data = client.get(f'/api/v1/blog/posts/{post_id}').get_json()['data']
    assert 'reviewed_by' not in data
    assert 'reviewed_at' not in data


def test_unpublishing_does_not_require_review(client, db_session):
    _, headers = _token(client, db_session)
    post_id = _create(client, headers, is_published=True, review_confirmed=True).get_json()['data']['id']

    res = client.put(f'/api/v1/admin/posts/{post_id}',
                     json={'is_published': False, 'content': '<p>Borrador nuevo</p>'}, headers=headers)
    assert res.status_code == 200
    assert res.get_json()['data']['is_published'] is False
    assert not _is_public(client, post_id)


def test_saving_a_draft_does_not_require_review(client, db_session):
    _, headers = _token(client, db_session)
    post_id = _create(client, headers).get_json()['data']['id']
    res = client.put(f'/api/v1/admin/posts/{post_id}', json={'title': 'Nuevo título'}, headers=headers)
    assert res.status_code == 200
    assert res.get_json()['data']['title'] == 'Nuevo título'


# --- C1: el editor carga el artículo y no borra lo que no envía ---

def test_admin_get_post_returns_drafts(client, db_session):
    _, headers = _token(client, db_session)
    post_id = _create(client, headers, references='[{"title": "OMS"}]').get_json()['data']['id']

    res = client.get(f'/api/v1/admin/posts/{post_id}', headers=headers)
    assert res.status_code == 200
    data = res.get_json()['data']
    assert data['title'] == 'Control prenatal'
    assert data['content'] == '<p>Texto</p>'
    assert data['references'] == '[{"title": "OMS"}]'
    assert data['is_published'] is False


def test_admin_get_post_not_found(client, db_session):
    _, headers = _token(client, db_session)
    assert client.get('/api/v1/admin/posts/999999', headers=headers).status_code == 404


def test_admin_get_post_requires_admin(client, db_session):
    _, admin = _token(client, db_session)
    post_id = _create(client, admin).get_json()['data']['id']
    _, doctor = _token(client, db_session, role='doctor')
    assert client.get(f'/api/v1/admin/posts/{post_id}', headers=doctor).status_code == 403
    assert client.get(f'/api/v1/admin/posts/{post_id}').status_code == 401


def test_update_without_references_keeps_them(client, db_session):
    _, headers = _token(client, db_session)
    post_id = _create(client, headers, references='[{"title": "OMS"}]').get_json()['data']['id']
    res = client.put(f'/api/v1/admin/posts/{post_id}', json={'content': '<p>Otro</p>'}, headers=headers)
    assert res.status_code == 200
    assert res.get_json()['data']['references'] == '[{"title": "OMS"}]'


# --- Prompts: la IA redacta un borrador, no habla como la doctora ---

def test_ai_prompts_do_not_impersonate_the_doctor():
    import inspect
    from utils import ai_services
    source = inspect.getsource(ai_services)
    assert 'Eres la Dra. Lina' not in source
