"""
Pytest configuration and fixtures for dra-lina-web.
"""
import pytest
from app import create_app
from app.extensions import db as _db


@pytest.fixture(scope='session')
def app():
    app = create_app('testing')
    with app.app_context():
        _db.create_all()
        yield app
        _db.drop_all()


@pytest.fixture(scope='function')
def db_session(app):
    with app.app_context():
        connection = _db.engine.connect()
        transaction = connection.begin()

        yield _db.session

        _db.session.remove()
        transaction.rollback()
        connection.close()


@pytest.fixture(scope='function')
def client(app):
    return app.test_client()


# --- Simulador de Claude (sin llamadas reales ni costo) ---

from types import SimpleNamespace


def claude_text(text, citations=None):
    return SimpleNamespace(type='text', text=text, citations=citations or [])


def claude_citation(url, cited_text):
    return SimpleNamespace(type='web_search_result_location', url=url, cited_text=cited_text)


def claude_search_results(*pairs):
    """Bloque web_search_tool_result con resultados (título, url)."""
    return SimpleNamespace(type='web_search_tool_result', content=[
        SimpleNamespace(type='web_search_result', title=t, url=u) for t, u in pairs
    ])


def claude_search_error(code='unavailable'):
    """Un error de búsqueda llega como objeto, no como lista."""
    return SimpleNamespace(type='web_search_tool_result',
                           content=SimpleNamespace(type='web_search_tool_result_error', error_code=code))


def claude_response(content=None, stop_reason='end_turn', parsed=None, category=None, container=None):
    return SimpleNamespace(
        content=content or [], stop_reason=stop_reason, parsed_output=parsed,
        stop_details=SimpleNamespace(type='refusal', category=category) if stop_reason == 'refusal' else None,
        container=SimpleNamespace(id=container) if container else None,
    )


class FakeClaude:
    """Cliente falso: devuelve en orden las respuestas armadas y guarda cada llamada."""

    def __init__(self):
        self.responses = []
        self.calls = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create, parse=self._parse))
        self.options = []

    def with_options(self, **options):
        self.options.append(options)
        return self

    def queue(self, *responses):
        self.responses.extend(responses)
        return self

    def _next(self, method, kwargs):
        # Copia de los mensajes: el cliente real los recibe serializados en cada llamada.
        self.calls.append((method, {**kwargs, 'messages': list(kwargs.get('messages', []))}))
        if not self.responses:
            raise AssertionError(f'Llamada a Claude no esperada ({method})')
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def _create(self, **kwargs):
        return self._next('create', kwargs)

    def _parse(self, **kwargs):
        return self._next('parse', kwargs)


@pytest.fixture
def fake_claude(monkeypatch):
    from app.services.ai import client as ai_client
    fake = FakeClaude()
    monkeypatch.setattr(ai_client, '_client', fake)
    for var in ('AI_TEXT_MODEL', 'AI_TEXT_MODELS', 'AI_TRUSTED_DOMAINS'):
        monkeypatch.delenv(var, raising=False)
    return fake
