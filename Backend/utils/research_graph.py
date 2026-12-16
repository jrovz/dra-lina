import logging
from typing import TypedDict, List

from langgraph.graph import StateGraph, END
from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel, Field

from app.services.ai import prompts
from app.services.ai.search import search
from .llm_config import parse
from .schemas import ResearchSynthesis

logger = logging.getLogger(__name__)

# Agente de Investigación Profunda (Deep Research): planificar → buscar → sintetizar.
# La búsqueda es la herramienta web de Claude; las referencias salen de sus resultados.

MAX_QUERIES = 3


class ResearchPlan(BaseModel):
    """Preguntas de búsqueda para investigar el tema."""
    queries: List[str] = Field(description="Hasta 3 preguntas de búsqueda específicas y breves.")


class ResearchState(TypedDict):
    topic: str
    steps: List[str]
    content: List[str]
    references: List[dict]
    final_report: dict


def _get_model_from_config(config: RunnableConfig):
    """Modelo pedido; None = el de la configuración (lo resuelve el cliente)."""
    return config.get("configurable", {}).get("model")


def plan_node(state: ResearchState, config: RunnableConfig):
    """Genera un plan de investigación (preguntas clave) con salida estructurada."""
    model = _get_model_from_config(config)
    logger.info("Planning research on: %s (model: %s)", state['topic'], model)
    plan = parse([{"role": "user", "content": prompts.plan_prompt(state['topic'])}],
                 ResearchPlan, model=model, effort="low", max_tokens=4000)
    steps = [q.strip() for q in plan.queries if q and q.strip()][:MAX_QUERIES]
    return {"steps": steps or [state['topic']]}


def search_node(state: ResearchState, config: RunnableConfig):
    """Busca las preguntas con la búsqueda web de Claude. Sin resultados → AIUnavailable."""
    model = _get_model_from_config(config)
    findings, references = search(state['topic'], state['steps'], model=model)
    logger.info("Web search returned %d sources", len(references))
    return {"content": [findings], "references": references}


def synthesize_node(state: ResearchState, config: RunnableConfig):
    """Sintetiza el reporte. Las referencias las pone el código, no el modelo."""
    model = _get_model_from_config(config)
    logger.info("Synthesizing report (model: %s)", model)
    references = state.get('references', [])
    prompt = prompts.synthesis_prompt(state['topic'], "\n\n".join(state['content']), references)
    result = parse([{"role": "user", "content": prompt}], ResearchSynthesis, model=model, effort="medium")
    report = result.model_dump()
    report['references'] = references
    return {"final_report": report}


# Construcción del Grafo
workflow = StateGraph(ResearchState)

workflow.add_node("planner", plan_node)
workflow.add_node("searcher", search_node)
workflow.add_node("synthesizer", synthesize_node)

workflow.set_entry_point("planner")
workflow.add_edge("planner", "searcher")
workflow.add_edge("searcher", "synthesizer")
workflow.add_edge("synthesizer", END)

# Compilación
research_app = workflow.compile()
