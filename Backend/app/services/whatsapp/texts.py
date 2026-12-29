"""Textos fijos del bot y lista de palabras de alarma.

⚖️ PENDIENTE: la Dra. Lina debe aprobar todo este archivo antes de abrir el bot al
público. Está separado del código para poder revisarlo de una sola lectura.
"""
import re
import unicodedata

# Se antepone a la primera respuesta de cada conversación.
WELCOME = (
    'Hola 👋 Soy el asistente automático del consultorio de la Dra. Lina Valencia. '
    'Puedo informarte sobre servicios, precios y horarios, y ayudarte a reservar.\n\n'
    'Por favor, no envíes información médica por aquí. Al escribirnos, tus mensajes se procesan '
    'como explica nuestra política de datos: {privacy_url}\n\n'
    'Para hablar con una persona: {contact}'
)

EMERGENCY = (
    '⚠️ Esto puede ser una urgencia y este chat no puede atenderla.\n\n'
    '*Llama ya al 123* o ve al servicio de urgencias más cercano.\n\n'
    'Este es un asistente automático: ninguna persona está leyendo este mensaje ahora.'
)

HANDOFF = 'Para hablar con una persona del consultorio: {contact}'

ONLY_TEXT = (
    'Solo puedo leer mensajes de texto: no abro audios, fotos ni documentos. '
    'Escríbeme tu pregunta o, si prefieres hablar con una persona: {contact}'
)

FAILURE = (
    'En este momento no puedo responderte. Escribe más tarde o comunícate con el consultorio: {contact}'
)

LIMIT = (
    'Por hoy no puedo responder más mensajes en este chat. Comunícate con el consultorio: {contact}\n\n'
    'Si es una urgencia, llama al 123.'
)

LINK_BUTTON = 'Reservar cita'  # WhatsApp admite 20 caracteres
LINK_BODY = 'Abre este enlace para terminar tu reserva en la web.'

# Expresiones de alarma, sin tildes y en minúsculas; `\w*` cubre las terminaciones.
# Es preferible una alarma de más que una de menos.
EMERGENCY_PATTERNS = (
    # Generales
    r'emergencias?', r'urgencias?', r'ambulancia', r'se (esta|me esta) muriendo', r'me (estoy muriendo|muero)',
    # Corazón y respiración
    r'dolor\w* (\w+ ){0,6}pecho', r'(duele|aprieta|oprime|opresion|presion) (\w+ ){0,5}pecho', r'infart\w*',
    r'no (puede|puedo|esta|logra|logro|deja) (\w+ )?respir\w*', r'no respira\w*',
    r'(dificultad|cuesta|trabajo|falta) (\w+ ){0,3}(respirar|aire)', r'me falta (el )?aire',
    r'(me|se) (\w+ ){0,2}ahog\w*', r'ahogandos?e?', r'asfixi\w*', r'atragant\w*',
    r'(labios|cara|piel) (\w+ ){0,2}(morad|azul)\w*', r'(esta|puso) (morad|azul)\w*',
    # Conciencia y sistema nervioso
    r'convuls\w*', r'desmay\w*', r'inconsciente', r'perd\w* (el conocimiento|la conciencia)',
    r'no (se )?(despierta|reacciona|responde a nada)', r'derrame', r'trombosis', r'paraliz\w*', r'le dio un ataque',
    r'(cara|boca) (\w+ ){0,2}torcida', r'no (puede|puedo) (hablar|mover)',
    # Sangrado y golpes
    r'hemorragi\w*', r'sangr(ado|ando|a mucho|e mucho)', r'bota\w* (\w+ ){0,2}sangre', r'vomit\w* (\w+ ){0,2}sangre',
    r'accidente', r'atropell\w*', r'apunal\w*', r'balazo', r'quemadura\w*',
    # Embarazo
    r'romp\w* (\w+ )?(fuente|aguas)', r'contracciones', r'(bebe|nino|nina) (\w+ ){0,3}no se (mueve|ha movido|esta moviendo)',
    r'no (se mueve|siento) (\w+ ){0,4}(bebe|nino|nina|moverse)', r'ya no se mueve', r'preeclampsia',
    # Tóxicos y alergia grave
    r'envenen\w*', r'intoxic\w*', r'sobredosis', r'anafila\w*', r'(tom\w*|trag\w*|beb\w*) (\w+ ){0,3}(veneno|cloro|limpido|muchas pastillas|todas las pastillas)',
    # Salud mental y violencia
    r'suicid\w*', r'(quitarme|quitarse) la vida', r'(matarme|matarse)', r'me quiero morir', r'quiero morir\w*',
    r'no quiero (seguir )?viv\w*', r'hacerme dano', r'cort\w* las venas', r'violaron', r'abus(aron|o sexual)',
)
_EMERGENCY = re.compile(r'\b(?:' + '|'.join(EMERGENCY_PATTERNS) + r')\b')


def normalize(text: str) -> str:
    """Minúsculas, sin tildes ni signos, con espacios simples."""
    plain = unicodedata.normalize('NFKD', text.lower())
    plain = ''.join(c for c in plain if not unicodedata.combining(c))
    return ' '.join(re.sub(r'[^\w]+', ' ', plain).split())


def is_emergency(text: str) -> bool:
    return bool(_EMERGENCY.search(normalize(text or '')))
