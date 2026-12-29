"""
Servicios de IA para generación de contenido de blog.
El texto y la búsqueda usan Claude (app/services/ai/); la imagen sigue con OpenAI/Gemini.
"""
import os
import re
import logging

from dotenv import load_dotenv

from app.services.ai import prompts
from app.services.ai.search import is_trusted_url
from .llm_config import create, parse, text_of, AIUnavailable
from .schemas import SeoMetadataSchema, BlogDraftSchema
from .research_graph import research_app

logger = logging.getLogger(__name__)

load_dotenv()

MAX_DRAFT_SOURCES = 5
MAX_DRAFT_KEYWORDS = 10


def research_topic(topic: str, model: str | None = None) -> dict:
    """
    Investiga un tema con el grafo planificar → buscar → sintetizar.

    Args:
        topic: El tema a investigar
        model: Modelo de Claude permitido; None = el de la configuración

    Returns:
        dict con puntos_clave, preguntas_frecuentes, keywords_seo y references
        (las referencias salen solo de los resultados reales de la búsqueda).

    Raises:
        AIUnavailable: si la búsqueda o el modelo fallan. No hay respaldo que invente contenido.
    """
    try:
        result = research_app.invoke({"topic": topic}, config={"configurable": {"model": model}})
    except AIUnavailable:
        raise
    except Exception:
        logger.exception("Research graph failed for topic: %s", topic)
        raise AIUnavailable()

    report = result.get("final_report")
    if not report:
        raise AIUnavailable()
    return report


def _research_context(research: dict) -> tuple[str, list[dict]]:
    """Convierte la investigación del editor en texto para el prompt y lista de fuentes."""
    context = ""
    puntos = research.get('puntos_clave', [])
    if puntos and isinstance(puntos, list):
        context += "\n\nPuntos clave de la investigación:\n"
        context += "\n".join(f"- {p}" for p in puntos if isinstance(p, str))

    # Preguntas frecuentes (puede ser lista de strings o de objetos)
    faqs = research.get('preguntas_frecuentes', [])
    if faqs and isinstance(faqs, list):
        context += "\n\nPreguntas frecuentes a responder:\n"
        for q in faqs:
            if isinstance(q, str):
                context += f"- {q}\n"
            elif isinstance(q, dict):
                context += f"- {q.get('pregunta', q.get('question', str(q)))}\n"

    keywords = [k.strip() for k in research.get('keywords_seo') or [] if isinstance(k, str) and k.strip()]
    if keywords:
        context += "\n\nPalabras clave del tema:\n"
        context += "\n".join(f"- {k}" for k in keywords[:MAX_DRAFT_KEYWORDS])

    # La investigación llega del navegador: solo pasan URLs https de dominios confiables.
    sources = []
    for ref in research.get('references', []) or []:
        if isinstance(ref, dict) and isinstance(ref.get('url'), str) and is_trusted_url(ref['url']):
            sources.append({'title': str(ref.get('title') or ref['url']), 'url': ref['url']})
    return context, sources[:MAX_DRAFT_SOURCES]


def generate_blog_draft(topic: str, tone: str = "profesional y empático",
                        model: str | None = None,
                        research: dict = None) -> dict:
    """
    Genera un borrador de blog estructurado con salida estructurada de Claude.
    Si se proporciona `research`, usa sus puntos clave, palabras clave y fuentes. El cuerpo no
    lleva referencias: el editor las guarda aparte (post.references) desde la
    investigación, y se descarta cualquier sección de referencias que escriba el modelo.
    Retorna un dict con 'title' y 'blocks' (lista de ContentBlock).
    Lanza AIUnavailable si falla: un error nunca se devuelve como contenido del artículo.
    """
    research_context, sources = ("", [])
    if research and isinstance(research, dict):
        research_context, sources = _research_context(research)
    sources_text = "\n".join(f"- {s['title']} ({s['url']})" for s in sources)

    prompt = prompts.draft_prompt(topic, tone, research_context, sources_text)

    try:
        result = parse([{"role": "user", "content": prompt}], BlogDraftSchema, model=model, effort="medium")
    except AIUnavailable:
        raise
    except Exception:
        logger.exception("Draft generation failed for topic: %s", topic)
        raise AIUnavailable()

    draft = result.model_dump()
    draft["blocks"] = _without_reference_section(draft["blocks"])
    return draft


_REFERENCE_HEADINGS = re.compile(r"^\W*(referencias|fuentes|bibliograf[ií]a)\b", re.IGNORECASE)


def _without_reference_section(blocks: list[dict]) -> list[dict]:
    """Corta el borrador en el primer título de referencias que escriba el modelo."""
    for i, block in enumerate(blocks):
        if block.get("type") in ("heading", "subheading") and _REFERENCE_HEADINGS.match(block.get("content", "")):
            return blocks[:i]
    return blocks


def generate_seo_metadata(title: str, content: str) -> dict:
    """
    Genera metadatos SEO con salida estructurada (modelo de la configuración).
    Lanza AIUnavailable si falla.
    """
    # Truncar contenido para el prompt
    content_preview = content[:2000] if len(content) > 2000 else content

    try:
        result = parse([{"role": "user", "content": prompts.seo_prompt(title, content_preview)}],
                       SeoMetadataSchema, effort="low", max_tokens=4000)
        return result.model_dump()
    except AIUnavailable:
        raise
    except Exception:
        logger.exception("SEO metadata generation failed")
        raise AIUnavailable()


def refine_block_content(content: str, action: str, context: str = "", model: str | None = None) -> str:
    """
    Reescribe un bloque según la acción del menú IA. Un fallo devuelve "Error: ..." (la ruta responde 502).
    """
    instruction = prompts.REFINE_ACTIONS.get(action, prompts.REFINE_DEFAULT)
    prompt = prompts.refine_prompt(content, instruction, context)

    try:
        response = create([{"role": "user", "content": prompt}], model=model, effort="low", max_tokens=8000)
        text = text_of(response)
        if not text:
            raise AIUnavailable()
        return text
    except Exception:
        logger.exception("Refine block failed (action: %s)", action)
        return "Error: no se pudo procesar el bloque."


def _save_generated_image(data: bytes) -> str:
    """Guarda la imagen en GENERATED_IMAGES_DIR y devuelve la URL pública (/api/v1/media/...)."""
    import uuid
    from datetime import datetime
    from app.media import generated_images_dir

    filename = f"gen_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}.png"
    directory = generated_images_dir()
    os.makedirs(directory, exist_ok=True)
    with open(os.path.join(directory, filename), "wb") as f:
        f.write(data)
    return f"/api/v1/media/{filename}"


def generate_featured_image(title: str, model: str = "dall-e-3") -> str:
    """
    Genera imagen. Mantenemos la lógica original pero usamos los clientes centralizados donde sea posible.
    Para DALL-E, LangChain tiene wrapper pero para generación de imagen directa a veces es mejor la API directa si devuelve URL.
    LangChain 'DallEAPIWrapper' existe, pero para mantener consistencia con el código anterior de guardado local (Gemini) 
    vs URL (DALL-E), adaptaremos ligeramente.
    """
    
    prompt_text = f"""
    Imagen profesional y cálida para un artículo médico sobre: "{title}".
    Estilo: Fotografía editorial suave, iluminación natural y colores cálidos.
    Tema: Salud familiar integral, crianza, bienestar.
    Sin texto. Sin rostros definidos.
    """
    
    try:
        if "gemini" in model.lower():
            # Usamos el cliente de Gemini via Google GenAI SDK directo porque LangChain ChatGoogleGenerativeAI 
            # está enfocado en chat/texto, aunque soporta multimodal input, output de imagen es diferente.
            # Podríamos instanciar el cliente aquí o exponerlo en llm_config. Importaremos directo por compatibilidad.
            from google import genai
            
            api_key = os.environ.get("GEMINI_API_KEY")
            client = genai.Client(api_key=api_key)
            
            response = client.models.generate_content(
                model=model if "flash" in model else "gemini-3-flash",
                contents=prompt_text,
                config={'response_mime_type': 'image/png'}
            )
            
            # Procesar imagen (lógica original)
            image_data = None
            if response.parts:
                for part in response.parts:
                    if part.inline_data:
                        image_data = part.inline_data.data
                        break
                        
            if not image_data:
                return "error: No se recibió imagen de Gemini."

            return _save_generated_image(image_data)

        else:
            # OpenAI DALL-E 3 - Ahora descargamos y guardamos localmente para consistencia
            import requests
            from openai import OpenAI
            
            client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))
            
            response = client.images.generate(
                model="dall-e-3",
                prompt=prompt_text,
                size="1024x1024",
                quality="standard",
                n=1,
            )
            image_url = response.data[0].url
            
            # Descargar imagen y guardar localmente
            img_response = requests.get(image_url, timeout=30)
            if img_response.status_code == 200:
                return _save_generated_image(img_response.content)
            else:
                return f"error: No se pudo descargar la imagen de DALL-E"

    except Exception as e:
        return f"error:{str(e)}"


def analyze_seo(title: str, content: str, keywords: list) -> dict:
    """
    Mantenemos la lógica original de análisis SEO por ahora, ya que es determinista y rápida.
    Podríamos moverla a un agente 'Reviewer' en el futuro.
    """
    # ... (Copiar lógica original o importarla si la separamos)
    # Para simplicidad, pego la lógica original de conteo de palabras
    
    clean_content = re.sub(r'<[^>]+>', ' ', content).lower()
    word_count = len(clean_content.split())
    
    issues = []
    score = 100
    
    if word_count < 300:
        issues.append("⚠️ Contenido muy corto (< 300 palabras)")
        score -= 20
    elif word_count < 600:
        issues.append("💡 Considera expandir a 600+ palabras")
        score -= 10
    
    if len(title) < 30:
        issues.append("⚠️ Título muy corto")
        score -= 10
    
    keyword_presence = {}
    for kw in keywords[:5]:
        kw_lower = kw.lower()
        count = clean_content.count(kw_lower)
        keyword_presence[kw] = count
        if count == 0:
            issues.append(f"❌ Keyword '{kw}' no encontrada")
            score -= 10
    
    return {
        "score": max(0, score),
        "issues": issues,
        "word_count": word_count,
        "keyword_presence": keyword_presence
    }
