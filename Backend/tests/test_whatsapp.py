"""
Bot de WhatsApp (plan docs/plan-chatbot-whatsapp.md, fase 1).

Claude, Meta y Redis son simulados: ninguna prueba sale a internet ni cuesta dinero.
"""
import hashlib
import hmac
import json
import logging
import os
import subprocess
import sys
import time
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import anthropic
import httpx
import pytest
import requests

from tests.conftest import claude_response, claude_text
from tests.test_phase2 import booking_setup  # noqa: F401

URL = '/api/v1/whatsapp/webhook'
PHONE = '573001234567'
CONTACT = '300 000 0000, lunes a viernes de 8 a 5'
SETTINGS = {
    'WHATSAPP_ENABLED': True, 'WHATSAPP_TOKEN': 'token-de-prueba', 'WHATSAPP_PHONE_NUMBER_ID': '111',
    'WHATSAPP_APP_SECRET': 'secreto-de-prueba', 'WHATSAPP_VERIFY_TOKEN': 'clave-de-prueba',
    'WHATSAPP_API_VERSION': 'v27.0', 'WHATSAPP_HANDOFF_CONTACT': CONTACT,
    'WHATSAPP_DAILY_PER_USER': 30, 'WHATSAPP_DAILY_TOTAL': 500,
    'PUBLIC_SITE_URL': 'https://consultorio.test/',
}


class FakeRedis:
    """Lo justo de Redis, con un reloj que las pruebas pueden adelantar."""

    def __init__(self):
        self.data, self.now = {}, 0

    def _alive(self, key):
        value, expires = self.data.get(key, (None, None))
        if expires is not None and expires <= self.now:
            self.data.pop(key)
            return None
        return value

    def get(self, key):
        return self._alive(key)

    def set(self, key, value, nx=False, ex=None):
        if nx and self._alive(key) is not None:
            return None
        self.data[key] = (value, self.now + ex if ex else None)
        return True

    def delete(self, key):
        self.data.pop(key, None)

    def incr(self, key):
        value = int(self._alive(key) or 0) + 1
        self.data[key] = (str(value), self.data.get(key, (None, None))[1])
        return value

    def expire(self, key, seconds):
        self.data[key] = (self.data[key][0], self.now + seconds)


class FakeMeta:
    """API de Meta simulada: guarda cada envío y responde lo que se le pida."""

    def __init__(self):
        self.requests, self.answers = [], []

    def post(self, url, json, headers, timeout):
        self.requests.append(SimpleNamespace(url=url, json=json, headers=headers))
        answer = self.answers.pop(0) if self.answers else (200, {})
        if isinstance(answer, Exception):
            raise answer
        status, body = answer
        return SimpleNamespace(ok=status < 400, status_code=status, json=lambda: body)

    @property
    def bodies(self):
        return [r.json['text']['body'] if r.json['type'] == 'text' else r.json['interactive']['body']['text']
                for r in self.requests]


@pytest.fixture
def store(monkeypatch):
    from app.services.whatsapp import conversation
    fake = FakeRedis()
    monkeypatch.setattr(conversation, '_client', fake)
    return fake


@pytest.fixture
def meta(monkeypatch):
    from app.services.whatsapp import client
    fake = FakeMeta()
    monkeypatch.setattr(client.requests, 'post', fake.post)
    monkeypatch.setattr(client, 'RETRY_WAIT_SECONDS', 0)
    return fake


@pytest.fixture
def bot(app, db_session, store, meta, fake_claude, monkeypatch):
    """Bot encendido. `bot.say(...)` procesa un mensaje como lo haría el worker."""
    from app.services.whatsapp import inbox
    from app.services.whatsapp.bot import handle
    monkeypatch.delenv('AI_BOT_MODEL', raising=False)
    for name, value in SETTINGS.items():
        monkeypatch.setitem(app.config, name, value)
    queue = []
    monkeypatch.setattr(inbox, 'enqueue', queue.append)

    def say(text='', **overrides):
        handle(inbox.read_messages(_payload(_message(text, **overrides)))[0])
        return meta.bodies[-1] if meta.requests else None

    return SimpleNamespace(say=say, queue=queue, meta=meta, claude=fake_claude, store=store)


def _message(text='', kind='text', **overrides):
    content = {'body': text} if kind == 'text' else {'id': 'media', 'caption': text}
    message = {'from': PHONE, 'from_user_id': 'CO.123', 'id': f'wamid.{time.monotonic_ns()}',
               'timestamp': str(int(time.time())), 'type': kind, kind: content, **overrides}
    return {k: v for k, v in message.items() if v is not None}


def _payload(*messages, number='111', **value):
    return {'object': 'whatsapp_business_account', 'entry': [{'id': '1', 'changes': [{
        'field': 'messages',
        'value': {'metadata': {'phone_number_id': number}, 'messages': list(messages), **value},
    }]}]}


def _post(client, payload, secret=SETTINGS['WHATSAPP_APP_SECRET'], signature=None):
    body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
    signature = signature or 'sha256=' + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return client.post(URL, data=body, headers={'X-Hub-Signature-256': signature})


def _use(name, _id='toolu_1', **args):
    return SimpleNamespace(type='tool_use', id=_id, name=name, input=args)


def _tools(*blocks):
    return claude_response(list(blocks), stop_reason='tool_use')


def _says(text):
    return claude_response([claude_text(text)])


def _result(bot, call=-1):
    """Resultado de herramienta que recibió Claude en esa llamada."""
    return bot.claude.calls[call][1]['messages'][-1]['content'][0]


# --- Webhook ---

def test_verification_echoes_the_challenge(client, bot):
    params = {'hub.mode': 'subscribe', 'hub.verify_token': 'clave-de-prueba', 'hub.challenge': '12345'}
    res = client.get(URL, query_string=params)
    assert (res.status_code, res.get_data(as_text=True), res.mimetype) == (200, '12345', 'text/plain')
    assert client.get(URL, query_string={**params, 'hub.verify_token': 'otra'}).status_code == 403


def test_verification_is_closed_without_a_configured_token(client, bot, app, monkeypatch):
    monkeypatch.setitem(app.config, 'WHATSAPP_VERIFY_TOKEN', '')
    assert client.get(URL, query_string={'hub.mode': 'subscribe', 'hub.verify_token': ''}).status_code == 403


def test_signed_message_is_queued(client, bot):
    assert _post(client, _payload(_message('¿Qué servicios hay? ñ'))).status_code == 200
    assert len(bot.queue) == 1
    assert bot.queue[0]['text'] == '¿Qué servicios hay? ñ'
    assert bot.queue[0]['recipient'] == {'to': PHONE}


@pytest.mark.parametrize('signature', ['sha256=' + '0' * 64, 'sha1=abc', 'ñ'])
def test_bad_signature_is_rejected(client, bot, signature):
    assert _post(client, _payload(_message('hola')), signature=signature).status_code == 403
    assert bot.queue == []


def test_missing_signature_or_secret_is_rejected(client, bot, app, monkeypatch):
    assert client.post(URL, json=_payload(_message('hola'))).status_code == 403
    monkeypatch.setitem(app.config, 'WHATSAPP_APP_SECRET', '')
    assert _post(client, _payload(_message('hola')), secret='').status_code == 403


def test_repeated_message_is_queued_once(client, bot):
    payload = _payload(_message('hola'))
    assert [_post(client, payload).status_code for _ in range(3)] == [200] * 3
    assert len(bot.queue) == 1


def test_message_is_accepted_again_if_the_queue_failed(client, bot, monkeypatch):
    from app.services.whatsapp import inbox

    def broken(message):
        raise ConnectionError('sin Redis')

    payload = _payload(_message('hola'))
    with monkeypatch.context() as m:
        m.setattr(inbox, 'enqueue', broken)
        assert _post(client, payload).status_code == 503  # Meta lo reintentará
    assert _post(client, payload).status_code == 200
    assert len(bot.queue) == 1


def test_switched_off_bot_ignores_messages(client, bot, app, monkeypatch):
    monkeypatch.setitem(app.config, 'WHATSAPP_ENABLED', False)
    assert _post(client, _payload(_message('hola'))).status_code == 200
    bot.say('hola')
    assert bot.queue == [] and bot.meta.requests == []


def test_incomplete_configuration_asks_meta_to_retry(client, bot, app, monkeypatch, caplog):
    monkeypatch.setitem(app.config, 'WHATSAPP_HANDOFF_CONTACT', '')
    assert _post(client, _payload(_message('hola'))).status_code == 503
    assert 'WHATSAPP_HANDOFF_CONTACT' in caplog.text


@pytest.mark.parametrize('payload', [
    b'no es json', b'[]', b'null', b'{"entry": 3}', b'{"entry": [null, {"changes": [{"field": "messages"}]}]}',
])
def test_odd_payloads_do_not_break_the_webhook(client, bot, payload):
    assert _post(client, payload).status_code == 200
    assert bot.queue == []


def test_reactions_and_other_numbers_are_ignored(client, bot):
    _post(client, _payload(_message(kind='reaction')))
    _post(client, _payload(_message('hola'), number='999'))
    assert bot.queue == []


def test_failed_delivery_is_logged_without_the_phone(client, bot, caplog):
    status = {'id': 'wamid.X', 'status': 'failed', 'recipient_id': PHONE, 'errors': [{'code': 131042}]}
    assert _post(client, _payload(statuses=[status])).status_code == 200
    assert '131042' in caplog.text and PHONE not in caplog.text


def test_webhook_is_exempt_from_the_general_limit(monkeypatch):
    """Con los límites encendidos, Meta puede pasar de 200 avisos por hora; el resto de la API no."""
    from app import create_app
    from app.config import TestingConfig
    from app.extensions import limiter
    monkeypatch.setattr(TestingConfig, 'RATELIMIT_ENABLED', True)
    monkeypatch.setattr(TestingConfig, 'RATELIMIT_STORAGE_URI', 'memory://')
    monkeypatch.setattr(TestingConfig, 'RATELIMIT_DEFAULT', '3/hour')
    monkeypatch.setattr(TestingConfig, 'WHATSAPP_APP_SECRET', 'secreto-de-prueba')
    was_enabled = limiter.enabled
    try:
        client = create_app('testing').test_client()
        assert [_post(client, _payload()).status_code for _ in range(8)] == [200] * 8
        assert client.get('/api/health').status_code == 200
        assert [client.get('/api/health').status_code for _ in range(4)][-1] == 429
    finally:
        limiter.enabled = was_enabled


# --- Conversación ---

def test_first_reply_welcomes_and_the_next_ones_do_not(bot):
    bot.claude.queue(_says('Tenemos consulta general.'), _says('Con gusto.'))
    first = bot.say('¿Qué servicios hay?')
    assert 'asistente automático' in first and 'https://consultorio.test/privacidad' in first
    assert CONTACT in first and first.endswith('Tenemos consulta general.')
    assert bot.say('Gracias') == 'Con gusto.'


def test_claude_is_called_with_its_own_model_and_the_history(bot):
    bot.claude.queue(_says('Uno'), _says('Dos'))
    bot.say('primera')
    bot.say('segunda')
    call = bot.claude.calls[1][1]
    assert call['model'] == 'claude-haiku-5-5'
    assert [m['content'] if m['role'] == 'user' else m['content'][0]['text']
            for m in call['messages'][:3]] == ['primera', 'Uno', 'segunda']


def test_bot_model_is_not_offered_to_the_blog(monkeypatch):
    from app.services.ai.models import allowed_models, resolve_model
    monkeypatch.delenv('AI_TEXT_MODELS', raising=False)
    assert 'claude-haiku-5-5' not in allowed_models()
    with pytest.raises(ValueError):
        resolve_model('claude-haiku-5-5')


def test_history_is_deleted_after_24_hours(bot):
    bot.claude.queue(_says('Uno'), _says('Dos'))
    bot.say('primera')
    bot.store.now += 24 * 3600
    assert 'asistente automático' in bot.say('segunda')
    assert len(bot.claude.calls[1][1]['messages']) == 1


def test_history_keeps_only_the_last_turns_and_no_thinking(bot):
    from app.services.whatsapp import conversation
    thinking = SimpleNamespace(type='thinking', thinking='', signature='x')
    for i in range(12):
        bot.claude.queue(_tools(thinking, _use('listar_servicios')), _says(f'r{i}'))
        bot.say(f'p{i}')
    turns = conversation.load(conversation.fingerprint('CO.123'))
    assert len(turns) == conversation.MAX_TURNS and turns[0][0]['content'] == 'p2'
    assert 'thinking' not in json.dumps(turns)
    # Dentro de una misma respuesta, en cambio, el razonamiento vuelve intacto
    assert thinking in bot.claude.calls[-1][1]['messages'][-2]['content']


def test_user_without_phone_is_answered_by_user_id(bot):
    bot.claude.queue(_says('Hola'))
    bot.say('hola', **{'from': None})
    sent = bot.meta.requests[0].json
    assert sent['recipient'] == 'CO.123' and 'to' not in sent


def test_redis_keys_and_logs_have_no_phone_or_text(bot, caplog):
    caplog.set_level(logging.INFO)
    bot.claude.queue(_says('Respuesta reservada'))
    bot.say('pregunta privada', from_user_id=None)
    assert not any(PHONE in key for key in bot.store.data)
    for secret in (PHONE, 'pregunta privada', 'Respuesta reservada', 'token-de-prueba'):
        assert secret not in caplog.text


# --- Urgencias ---

@pytest.mark.parametrize('text', [
    'Tengo un dolor muy fuerte en el pecho', 'me duele el pecho', 'Mi mamá NO PUEDE RESPIRAR', 'mi hijo convulsionó',
    'se desmayó mi papá', 'tengo una hemorragia', 'estoy sangrando mucho', 'me quiero morir',
    'pienso en el suicidio', 'rompí fuente', 'mi bebé no se mueve desde ayer', 'es una emergencia',
    'se tomó un veneno', 'creo que es un infarto', 'mi abuelo está inconsciente', 'me falta el aire',
    'tiene los labios morados', 'no respira', 'se está ahogando', 'no quiero vivir más',
    'me duele mucho aquí en todo el pecho', 'perdió el conocimiento', 'el bebé no se ha movido hoy',
    'se tomó muchas pastillas', 'está botando sangre', 'se cortó las venas', 'mi niño no se despierta',
])
def test_emergency_gets_the_fixed_reply_without_ai(bot, text):
    reply = bot.say(text)
    assert '123' in reply and 'urgencias' in reply
    assert bot.claude.calls == []


@pytest.mark.parametrize('text', [
    'Necesito una cita urgente', '¿Cuánto cuesta la ecografía de embarazo?', 'Quiero cita para mi bebé',
    '¿Atienden mañana?', 'Me duele la rodilla', 'Vivo en Rovira', '¿Tienen cita para control de presión?',
    'No puedo ir el martes', '¿Hacen ecografía de pecho?', 'Tomo pastillas para la tensión', '¿Toman la presión?', 'Dolor de espalda',
])
def test_ordinary_questions_are_not_emergencies(text):
    from app.services.whatsapp.texts import is_emergency
    assert not is_emergency(text)


def test_emergency_is_answered_beyond_the_daily_limit_and_in_captions(bot, app, monkeypatch):
    monkeypatch.setitem(app.config, 'WHATSAPP_DAILY_PER_USER', 0)
    assert '*Llama ya al 123*' in bot.say('no puede respirar')
    assert '*Llama ya al 123*' in bot.say('está convulsionando', kind='image')


def test_emergency_does_not_depend_on_redis(bot, monkeypatch):
    from app.services.whatsapp import conversation

    def down():
        raise ConnectionError('sin Redis')

    monkeypatch.setattr(conversation, 'get_redis', down)
    assert '123' in bot.say('no puede respirar')


def test_claude_can_raise_the_emergency_the_list_missed(bot):
    bot.claude.queue(_tools(_use('avisar_urgencia')))
    reply = bot.say('a mi hermana se le fue el color y no contesta')
    assert '*Llama ya al 123*' in reply
    assert len(bot.meta.requests) == 1


# --- Otros tipos, fallos y límites ---

@pytest.mark.parametrize('kind', ['audio', 'image', 'document', 'location', 'sticker'])
def test_other_kinds_are_not_opened(bot, kind):
    reply = bot.say(kind=kind)
    assert 'Solo puedo leer mensajes de texto' in reply and CONTACT in reply
    assert bot.claude.calls == [] and len(bot.meta.requests) == 1


@pytest.mark.parametrize('answer', [
    anthropic.APIConnectionError(request=httpx.Request('POST', 'https://api.test')),
    claude_response(stop_reason='refusal', category='general_harms'),
    claude_response([claude_text('a medi')], stop_reason='max_tokens'),
    claude_response([]),
])
def test_ai_failure_gives_the_contact(bot, answer):
    bot.claude.queue(answer)
    reply = bot.say('hola')
    assert 'no puedo responderte' in reply and CONTACT in reply and 'a medi' not in reply


def test_endless_tool_use_stops(bot):
    from app.services.whatsapp.bot import MAX_ROUNDS
    bot.claude.queue(*[_tools(_use('listar_servicios')) for _ in range(MAX_ROUNDS)])
    assert 'no puedo responderte' in bot.say('hola')


def test_unexpected_error_still_answers_and_hides_the_message(bot, monkeypatch, caplog):
    from app.services.whatsapp import tools

    def broken(*args):
        raise RuntimeError('detalle con pregunta privada')

    monkeypatch.setattr(tools, 'run', broken)
    bot.claude.queue(_tools(_use('listar_servicios')))
    assert 'no puedo responderte' in bot.say('pregunta privada')
    assert 'RuntimeError' in caplog.text and 'pregunta privada' not in caplog.text


@pytest.mark.parametrize('setting', ['WHATSAPP_DAILY_PER_USER', 'WHATSAPP_DAILY_TOTAL'])
def test_daily_limit_warns_once_and_then_is_silent(bot, app, monkeypatch, setting):
    monkeypatch.setitem(app.config, setting, 1)
    bot.claude.queue(_says('Uno'))
    for text in ('a', 'b', 'c', 'd'):
        bot.say(text)
    assert len(bot.meta.requests) == 2 and CONTACT in bot.meta.bodies[-1]
    assert len(bot.claude.calls) == 1


def test_old_messages_are_not_answered(bot):
    bot.say('hola', timestamp=str(int(time.time()) - 13 * 3600))
    assert bot.meta.requests == []


def test_meta_request_and_retry(bot, caplog):
    bot.claude.queue(_says('Hola'))
    bot.meta.answers = [(500, {}), (200, {})]
    bot.say('hola')
    request = bot.meta.requests[0]
    assert request.url == 'https://graph.facebook.com/v27.0/111/messages'
    assert request.headers == {'Authorization': 'Bearer token-de-prueba'}
    assert request.json['messaging_product'] == 'whatsapp' and request.json['to'] == PHONE
    assert len(bot.meta.requests) == 2


@pytest.mark.parametrize('answer', [(400, {'error': {'code': 131047}}), requests.ReadTimeout()])
def test_meta_rejection_or_timeout_is_not_repeated(bot, caplog, answer):
    bot.claude.queue(_says('Hola'))
    bot.meta.answers = [answer]
    bot.say('hola')
    assert len(bot.meta.requests) == 1
    assert 'WhatsApp no aceptó un mensaje' in caplog.text


# --- Herramientas ---

def _tomorrow():
    from app.services.booking import clinic_now
    return (clinic_now() + timedelta(days=1)).date()


def test_services_and_doctors_come_from_the_database(bot, booking_setup):  # noqa: F811
    doctor, service = booking_setup
    service.price = 1250000
    bot.claude.queue(_tools(_use('listar_servicios')), _tools(_use('listar_medicos')), _says('Listo'))
    bot.say('precios')
    services = json.loads(_result(bot, 1)['content'])['servicios']
    assert {'id': service.id, 'nombre': service.name, 'precio': '$1.250.000', 'duracion_minutos': 30} in services
    listed = next(d for d in json.loads(_result(bot, 2)['content'])['medicos'] if d['id'] == doctor.id)
    assert listed['nombre'] == 'Dra. Test' and listed['horario']['lunes'] == ['08:00 a 12:00']


def test_slots_are_real_and_few(bot, booking_setup):  # noqa: F811
    from app.services.booking import get_available_slots
    doctor, service = booking_setup
    day = _tomorrow()
    bot.claude.queue(_tools(_use('buscar_cupos', servicio_id=service.id, medico_id=doctor.id,
                                 desde=day.isoformat())), _says('Listo'))
    bot.say('cupos')
    days = json.loads(_result(bot)['content'])['dias']
    assert len(days) == 3 and days[0]['fecha'] == day.isoformat()
    hours = days[0]['opciones'][0]['horas']
    free = get_available_slots(doctor.id, day, 30)
    assert len(hours) == 4 and set(hours) <= set(free) and (hours[0], hours[-1]) == (free[0], free[-1])


def test_afternoon_search_finds_nothing_for_a_morning_doctor(bot, booking_setup):  # noqa: F811
    doctor, service = booking_setup
    bot.claude.queue(_tools(_use('buscar_cupos', servicio_id=service.id, medico_id=doctor.id, jornada='tarde')),
                     _says('No hay'))
    bot.say('cupos')
    assert json.loads(_result(bot)['content'])['dias'] == []


@pytest.mark.parametrize('name, args', [
    ('buscar_cupos', {}), ('buscar_cupos', {'servicio_id': 'uno'}), ('buscar_cupos', {'servicio_id': 10 ** 20}),
    ('buscar_cupos', {'servicio_id': True}), ('buscar_cupos', {'servicio_id': 999999}),
    ('enlace_reserva', {'fecha': '2030-01-01'}), ('enlace_reserva', {'servicio_id': 999999}),
    ('enlace_reserva', {'fecha': '2030-01-01', 'hora': '09:00'}), ('borrar_cita', {}),
])
def test_invalid_tool_requests_are_returned_as_errors(bot, name, args):
    bot.claude.queue(_tools(_use(name, **args)), _says('Perdona'))
    bot.say('hola')
    assert _result(bot)['is_error'] is True
    assert bot.meta.requests[-1].json['type'] == 'text'


def test_booking_link_is_built_by_the_server(bot, booking_setup):  # noqa: F811
    doctor, service = booking_setup
    day = _tomorrow().isoformat()
    bot.claude.queue(_tools(_use('enlace_reserva', servicio_id=service.id, medico_id=doctor.id, fecha=day, hora='09:00')),
                     _says('Termina tu reserva aquí: https://malo.test/x'))
    body = bot.say('quiero a las 9')
    action = bot.meta.requests[-1].json['interactive']['action']
    url = urlparse(action['parameters']['url'])
    assert f'{url.scheme}://{url.netloc}{url.path}' == 'https://consultorio.test/reservar'
    assert parse_qs(url.query) == {'service': [str(service.id)], 'doctor': [str(doctor.id)],
                                   'date': [day], 'time': ['09:00']}
    assert len(action['parameters']['display_text']) <= 20
    assert 'malo.test' not in body


def test_booking_link_refuses_a_taken_or_closed_hour(bot, booking_setup):  # noqa: F811
    doctor, service = booking_setup
    bot.claude.queue(_tools(_use('enlace_reserva', servicio_id=service.id, medico_id=doctor.id,
                                 fecha=_tomorrow().isoformat(), hora='20:00')), _says('Esa hora no está libre.'))
    bot.say('a las 8 de la noche')
    assert _result(bot)['is_error'] is True and 'no está disponible' in _result(bot)['content']
    assert bot.meta.requests[-1].json['type'] == 'text'


def test_long_reply_with_link_is_split(bot):
    bot.claude.queue(_tools(_use('enlace_reserva')), _says('x' * 1500))
    bot.say('hola')
    assert [r.json['type'] for r in bot.meta.requests] == ['text', 'interactive']
    assert bot.meta.requests[1].json['interactive']['action']['parameters']['url'] == 'https://consultorio.test/reservar'


def test_handoff_always_includes_the_contact(bot):
    bot.claude.queue(_says('Hola'), _tools(_use('pasar_a_persona', motivo='pide_persona')), _says('Claro.'))
    bot.say('hola')
    assert CONTACT in bot.say('quiero hablar con alguien')


def test_parallel_tools_go_back_in_one_message(bot):
    bot.claude.queue(_tools(_use('listar_servicios', 'a'), _use('listar_medicos', 'b')), _says('Listo'))
    bot.say('hola')
    assert [r['tool_use_id'] for r in bot.claude.calls[1][1]['messages'][-1]['content']] == ['a', 'b']


def test_reply_cleaning():
    from app.services.whatsapp.bot import clean_reply
    assert clean_reply('**Hola** mira [la web](https://x.test) o www.x.test/a') == '*Hola* mira la web o'


# --- Worker ---

def test_worker_loads_the_task():
    """Arranca Celery aparte, como en el servidor: sin `include` no conocería ninguna tarea."""
    code = ("from celery_app import celery; celery.loader.import_default_modules(); "
            "t = celery.tasks['whatsapp.reply']; assert t.ignore_result; "
            "t({'id': 'x', 'user': 'x', 'recipient': {'to': 'x'}, 'type': 'text', 'text': '', 'sent_at': 0}); print('ok')")
    env = {**os.environ, 'FLASK_ENV': 'testing'}
    done = subprocess.run([sys.executable, '-c', code], cwd=Path(__file__).parent.parent, env=env,
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 0 and done.stdout.strip() == 'ok', done.stderr
