"""
Estudio de IA con Claude (plan docs/plan-ia-claude.md, opción A).

Todo con el cliente simulado de conftest.py: ninguna prueba llama a la API real.
"""
import uuid

import pytest
from werkzeug.security import generate_password_hash

from tests.conftest import (
    claude_citation, claude_response, claude_search_error, claude_search_results, claude_text,
)

TOPIC = 'Control prenatal'
SEARCH_RESULTS = (
    ('Atención prenatal - OMS', 'https://www.who.int/prenatal'),
    ('Guía de control prenatal - MinSalud', 'https://www.minsalud.gov.co/guia-prenatal'),
)


def _headers(client, db_session):
    from app.models import User
    username = f'admin_{uuid.uuid4().hex[:8]}'
    db_session.add(User(username=username, password_hash=generate_password_hash('pass-123'), role='admin'))
    db_session.commit()
    res = client.post('/api/v1/auth/login', json={'username': username, 'password': 'pass-123'})
    return {'Authorization': f"Bearer {res.get_json()['access_token']}"}


def _plan():
    from utils.research_graph import ResearchPlan
    return claude_response(parsed=ResearchPlan(queries=['¿Cuántos controles?', '¿Qué exámenes?', '¿Cuándo empezar?', 'extra']))


def _search_ok():
    return claude_response([
        claude_search_results(*SEARCH_RESULTS),
        claude_text('Se recomiendan al menos ocho contactos.',
                    citations=[claude_citation('https://www.who.int/prenatal', 'al menos ocho contactos')]),
    ])


def _synthesis():
    from utils.schemas import ResearchSynthesis
    return claude_response(parsed=ResearchSynthesis(
        puntos_clave=['Al menos ocho contactos'], preguntas_frecuentes=['¿Cuándo empezar?'], keywords_seo=['control prenatal'],
    ))


def _queue_research(fake):
    fake.queue(_plan(), _search_ok(), _synthesis())


# --- Investigación: referencias reales y sin contenido inventado (C4) ---

def test_research_references_come_only_from_search_results(client, db_session, fake_claude):
    _queue_research(fake_claude)
    res = client.post('/api/v1/ai/research', json={'topic': TOPIC}, headers=_headers(client, db_session))

    assert res.status_code == 200
    research = res.get_json()['research']
    # Contrato con el editor
    assert set(research) == {'puntos_clave', 'preguntas_frecuentes', 'keywords_seo', 'references'}
    assert [r['url'] for r in research['references']] == [u for _, u in SEARCH_RESULTS]
    assert research['references'][0]['snippet'] == 'al menos ocho contactos'


def test_synthesis_cannot_add_references(fake_claude):
    """Aunque el modelo devuelva referencias propias, se descartan: solo valen las de la búsqueda."""
    from utils.research_graph import synthesize_node
    from utils.schemas import ResearchResult
    invented = ResearchResult(puntos_clave=['x'], preguntas_frecuentes=[], keywords_seo=[],
                              references=[{'title': 'Estudio inventado', 'url': 'https://inventado.example'}])
    fake_claude.queue(claude_response(parsed=invented))
    real = [{'title': 'OMS', 'url': 'https://www.who.int/prenatal', 'snippet': ''}]

    out = synthesize_node({'topic': TOPIC, 'content': ['hallazgos'], 'references': real}, {})

    assert out['final_report']['references'] == real


def test_plan_keeps_at_most_three_queries(fake_claude):
    from utils.research_graph import plan_node
    fake_claude.queue(_plan())
    assert len(plan_node({'topic': TOPIC}, {})['steps']) == 3


def test_search_without_results_returns_502_without_content(client, db_session, fake_claude):
    fake_claude.queue(_plan(), claude_response([claude_search_error(), claude_text('Según mi conocimiento...')]))
    res = client.post('/api/v1/ai/research', json={'topic': TOPIC}, headers=_headers(client, db_session))

    assert res.status_code == 502
    body = res.get_json()
    assert 'research' not in body
    assert 'fuentes' in body['error']
    # No hubo una llamada más para "imaginar" la búsqueda
    assert len(fake_claude.calls) == 2


def test_search_uses_claude_web_search_on_trusted_domains(fake_claude):
    from app.services.ai.search import search
    fake_claude.queue(_search_ok())
    search(TOPIC, ['¿Cuántos controles?'])

    tool = fake_claude.calls[0][1]['tools'][0]
    assert tool['type'] == 'web_search_20260318'
    assert tool['max_uses'] == 5
    assert 'minsalud.gov.co' in tool['allowed_domains']


def test_search_pause_is_continued_until_done(fake_claude):
    from app.services.ai.search import search
    paused = claude_response([claude_search_results(SEARCH_RESULTS[0])], stop_reason='pause_turn', container='cont_1')
    done = claude_response([claude_search_results(SEARCH_RESULTS[1]), claude_text('Resumen')])
    fake_claude.queue(paused, done)

    findings, sources = search(TOPIC, ['q'])

    assert len(fake_claude.calls) == 2
    second = fake_claude.calls[1][1]
    assert second['messages'][-1] == {'role': 'assistant', 'content': paused.content}
    assert second['container'] == 'cont_1'
    assert findings == 'Resumen'
    # Las fuentes del tramo anterior a la pausa no se pierden
    assert [s['url'] for s in sources] == [u for _, u in SEARCH_RESULTS]


def test_time_budget_stops_before_exceeding_gunicorn(fake_claude, monkeypatch):
    from app.services.ai import AIUnavailable, client as ai
    fake_claude.queue(claude_response([claude_text('ok')]))
    with ai.time_budget(100):
        ai.create([{'role': 'user', 'content': 'hola'}])
    # Con plazo, la espera se ajusta a lo que queda y no se reintenta
    assert fake_claude.options[0]['max_retries'] == 0
    assert fake_claude.options[0]['timeout'] <= 100

    with pytest.raises(AIUnavailable):
        with ai.time_budget(5):
            ai.create([{'role': 'user', 'content': 'hola'}])
    assert len(fake_claude.calls) == 1


# --- Modelos permitidos (A3) ---

@pytest.mark.parametrize('url,body', [
    ('/api/v1/ai/research', {'topic': TOPIC}),
    ('/api/v1/ai/generate-draft', {'topic': TOPIC}),
    ('/api/v1/ai/refine-block', {'content': 'Texto', 'action': 'shorten'}),
])
def test_disallowed_model_is_rejected(client, db_session, fake_claude, url, body):
    res = client.post(url, json={**body, 'model': 'gpt-4o'}, headers=_headers(client, db_session))
    assert res.status_code == 400
    assert fake_claude.calls == []


def test_default_model_comes_from_configuration(client, db_session, fake_claude, monkeypatch):
    fake_claude.queue(claude_response([claude_text('Texto corto.')]))
    res = client.post('/api/v1/ai/refine-block', json={'content': 'Texto', 'action': 'shorten'},
                      headers=_headers(client, db_session))
    assert res.status_code == 200
    assert fake_claude.calls[0][1]['model'] == 'claude-opus-5-5'

    monkeypatch.setenv('AI_TEXT_MODEL', 'claude-sonnet-5-5')
    fake_claude.queue(claude_response([claude_text('Texto corto.')]))
    client.post('/api/v1/ai/refine-block', json={'content': 'Texto', 'action': 'shorten'},
                headers=_headers(client, db_session))
    assert fake_claude.calls[1][1]['model'] == 'claude-sonnet-5-5'


def test_empty_model_list_falls_back_to_defaults(monkeypatch):
    from app.services.ai.models import default_model, resolve_model
    monkeypatch.setenv('AI_TEXT_MODELS', ',')
    assert default_model() == 'claude-opus-5-5'
    assert resolve_model(None) == 'claude-opus-5-5'


def test_every_call_sets_effort_and_fallback_without_thinking(fake_claude):
    from app.services.ai import client as ai
    fake_claude.queue(claude_response([claude_text('ok')]))
    ai.create([{'role': 'user', 'content': 'hola'}], effort='low')

    params = fake_claude.calls[0][1]
    assert params['output_config'] == {'effort': 'low'}
    assert params['fallbacks'] == 'default'
    assert params['betas'] == ['server-side-fallback-2026-07-01']
    assert 'thinking' not in params


# --- Rechazos y errores ---

def test_refusal_raises_ai_unavailable(fake_claude):
    from app.services.ai import AIUnavailable, client as ai
    fake_claude.queue(claude_response(stop_reason='refusal', category='bio'))
    with pytest.raises(AIUnavailable):
        ai.create([{'role': 'user', 'content': 'hola'}])


def test_api_error_raises_ai_unavailable_without_details(fake_claude):
    import anthropic
    import httpx2
    from app.services.ai import AIUnavailable, client as ai
    fake_claude.queue(anthropic.APIConnectionError(request=httpx2.Request('POST', 'https://api.anthropic.com')))
    with pytest.raises(AIUnavailable) as exc:
        ai.create([{'role': 'user', 'content': 'hola'}])
    assert 'Connection' not in exc.value.message


def test_refine_refusal_returns_502(client, db_session, fake_claude):
    fake_claude.queue(claude_response(stop_reason='refusal'))
    res = client.post('/api/v1/ai/refine-block', json={'content': 'Texto', 'action': 'expand'},
                      headers=_headers(client, db_session))
    assert res.status_code == 502
    assert 'refined_content' not in res.get_json()


# --- Contrato del borrador y del menú IA ---

def test_generate_draft_keeps_contract_and_drops_model_references(client, db_session, fake_claude):
    from utils.schemas import BlogDraftSchema
    draft = BlogDraftSchema(title='Control prenatal', blocks=[
        {'type': 'paragraph', 'content': 'Intro'},
        {'type': 'heading', 'content': 'Referencias'},
        {'type': 'list', 'content': 'Estudio inventado: https://inventado.example'},
    ])
    fake_claude.queue(claude_response(parsed=draft))
    research = {
        'puntos_clave': ['Al menos ocho contactos'],
        'references': [{'title': t, 'url': u} for t, u in SEARCH_RESULTS] + [
            {'title': 'Sin URL'},
            {'title': 'Dominio ajeno', 'url': 'https://blog-cualquiera.example/x'},
            {'title': 'Sin https', 'url': 'http://www.who.int/x'},
        ],
    }

    res = client.post('/api/v1/ai/generate-draft', json={'topic': TOPIC, 'research': research},
                      headers=_headers(client, db_session))

    assert res.status_code == 200
    content = res.get_json()['content']
    assert set(content) == {'title', 'blocks'}
    # Las referencias van aparte (post.references), nunca en el cuerpo
    assert content['blocks'] == [{'type': 'paragraph', 'content': 'Intro'}]
    prompt = fake_claude.calls[0][1]['messages'][0]['content']
    assert SEARCH_RESULTS[0][1] in prompt and 'Al menos ocho contactos' in prompt
    assert '<investigacion>' in prompt
    assert 'blog-cualquiera' not in prompt and 'http://www.who.int' not in prompt


def test_draft_without_research_still_forbids_inventing_sources(fake_claude):
    from utils.ai_services import generate_blog_draft
    from utils.schemas import BlogDraftSchema
    fake_claude.queue(claude_response(parsed=BlogDraftSchema(title='t', blocks=[])))
    generate_blog_draft(TOPIC)
    prompt = fake_claude.calls[0][1]['messages'][0]['content']
    assert 'No inventes fuentes' in prompt and 'No escribas una sección de referencias' in prompt


def test_refine_block_keeps_contract(client, db_session, fake_claude):
    fake_claude.queue(claude_response([claude_text('  Texto más corto.  ')]))
    res = client.post('/api/v1/ai/refine-block', json={'content': 'Texto largo', 'action': 'shorten'},
                      headers=_headers(client, db_session))
    assert res.status_code == 200
    assert res.get_json() == {'refined_content': 'Texto más corto.'}


def test_research_route_applies_time_budget_to_every_graph_step(client, db_session, fake_claude):
    _queue_research(fake_claude)
    client.post('/api/v1/ai/research', json={'topic': TOPIC}, headers=_headers(client, db_session))
    # Los 3 pasos del grafo (planificar, buscar, sintetizar) respetan el plazo de la ruta
    assert len(fake_claude.options) == 3
    assert all(o['max_retries'] == 0 for o in fake_claude.options)


# --- Errores del borrador (A4), reglas médicas (M1) y palabras clave (M6) ---

@pytest.mark.parametrize('failure', [
    claude_response(stop_reason='refusal'),
    claude_response(parsed=None),
    RuntimeError('clave sk-secreta'),
])
def test_draft_failure_returns_502_without_content(client, db_session, fake_claude, failure):
    fake_claude.queue(failure)
    res = client.post('/api/v1/ai/generate-draft', json={'topic': TOPIC}, headers=_headers(client, db_session))
    assert res.status_code == 502
    assert set(res.get_json()) == {'error'}
    assert 'sk-secreta' not in res.get_data(as_text=True)


def test_seo_metadata_failure_raises(fake_claude):
    from app.services.ai import AIUnavailable
    from utils.ai_services import generate_seo_metadata
    fake_claude.queue(RuntimeError('fallo'))
    with pytest.raises(AIUnavailable):
        generate_seo_metadata('Título', 'Contenido')


def test_writing_prompts_carry_medical_rules():
    from app.services.ai import prompts
    draft = prompts.draft_prompt(TOPIC, 'cercano', '', '')
    assert prompts.MEDICAL_RULES in draft and 'consultar al médico' in draft
    assert prompts.MEDICAL_RULES in prompts.synthesis_prompt(TOPIC, 'hallazgos', [])
    for instruction in prompts.REFINE_ACTIONS.values():
        assert 'No añadas dosis' in prompts.refine_prompt('Texto', instruction, '')
    assert 'datos precisos' not in prompts.REFINE_ACTIONS['scientific']


def test_draft_receives_research_keywords(fake_claude):
    from utils.ai_services import generate_blog_draft
    from utils.schemas import BlogDraftSchema
    fake_claude.queue(claude_response(parsed=BlogDraftSchema(title='t', blocks=[])))
    generate_blog_draft(TOPIC, research={'keywords_seo': ['salud materna', '', 7]})
    prompt = fake_claude.calls[0][1]['messages'][0]['content']
    inside = prompt.split('<investigacion>')[1].split('</investigacion>')[0]
    assert '- salud materna' in inside and '- 7' not in inside
