"""Herramientas del bot: solo leen. Claude las pide y este módulo valida y ejecuta.

La dirección de reserva y los avisos de urgencia salen de aquí, no del texto de Claude.
"""
import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from urllib.parse import urlencode

from flask import current_app

from app.extensions import db
from app.services.booking import clinic_now, get_available_slots, last_bookable_date, validate_booking

from . import settings

logger = logging.getLogger(__name__)

DAYS = ('lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo')
SEARCH_DAYS = 30
MAX_DAYS = 3
MAX_HOURS = 4  # por jornada: suficientes para elegir sin llenar el chat
HANDOFF_REASONS = ('pide_persona', 'tema_medico', 'cita_existente', 'datos_personales', 'otro')


@dataclass
class Outcome:
    """Lo que las herramientas decidieron durante una respuesta."""
    link: str | None = None
    handoff: bool = False
    emergency: bool = False


class ToolError(Exception):
    """Petición de Claude que no se puede atender; el texto se le devuelve para que corrija."""


def _tool(name, description, properties=None, required=()):
    return {'name': name, 'description': description, 'input_schema': {
        'type': 'object', 'properties': properties or {}, 'required': list(required),
        'additionalProperties': False,
    }}


_SERVICE = {'type': 'integer', 'description': 'id que devuelve listar_servicios'}
_DOCTOR = {'type': 'integer', 'description': 'id que devuelve listar_medicos'}

DEFINITIONS = [
    _tool('listar_servicios', 'Servicios del consultorio con su precio en pesos colombianos y su duración. '
                              'Úsala siempre antes de hablar de servicios o precios.'),
    _tool('listar_medicos', 'Médicos del consultorio, su especialidad y su horario semanal habitual. '
                            'No dice qué horas están libres: para eso está buscar_cupos.'),
    _tool('buscar_cupos',
          'Horas libres reales de los próximos días con atención. Devuelve una muestra de cada día, no todas. '
          'Si la persona pide una hora exacta que no aparece, compruébala con enlace_reserva.',
          {'servicio_id': _SERVICE,
           'medico_id': {**_DOCTOR, 'description': _DOCTOR['description'] + '. Omítelo para buscar en todos.'},
           'desde': {'type': 'string', 'description': 'Primer día que sirve, AAAA-MM-DD. Por defecto, hoy.'},
           'jornada': {'type': 'string', 'enum': ['manana', 'tarde'], 'description': 'Omítelo si le da igual.'}},
          ['servicio_id']),
    _tool('enlace_reserva',
          'Prepara el botón que abre la web de reservas con lo elegido ya marcado. El sistema lo envía junto a tu '
          'respuesta. Pasa solo lo que la persona haya elegido; fecha y hora van juntas y necesitan servicio y '
          'médico. Comprueba que la hora siga libre. No crea la cita: la persona la termina en la web.',
          {'servicio_id': _SERVICE, 'medico_id': _DOCTOR,
           'fecha': {'type': 'string', 'description': 'AAAA-MM-DD'},
           'hora': {'type': 'string', 'description': 'HH:MM en 24 horas'}}),
    _tool('pasar_a_persona',
          'Devuelve el contacto del consultorio para que la persona hable con alguien del equipo. Úsala si lo pide, '
          'si pregunta por una cita que ya tiene, por algo médico o por sus datos, o si no puedes ayudar.',
          {'motivo': {'type': 'string', 'enum': list(HANDOFF_REASONS)}}, ['motivo']),
    _tool('avisar_urgencia',
          'Envía el aviso fijo de urgencias (línea 123) en lugar de tu respuesta. Úsala en cuanto el mensaje describa '
          'algo que podría necesitar atención inmediata, para quien escribe o para otra persona. Ante la duda, úsala.'),
]


def run(name: str, args, outcome: Outcome) -> dict:
    """Ejecuta una herramienta. Lanza ToolError si la petición no es válida."""
    handler = _HANDLERS.get(name)
    if not handler:
        raise ToolError(f'No existe la herramienta {name}.')
    return handler(args if isinstance(args, dict) else {}, outcome)


# --- Lectura de los datos que envía Claude ---

def _service(args):
    from app.models import Service
    service = db.session.get(Service, _id(args, 'servicio_id'))
    if not service:
        raise ToolError('Ese servicio no existe. Usa un id de listar_servicios.')
    return service


def _doctor(args):
    doctor = next((d for d in _doctors() if d.id == _id(args, 'medico_id')), None)
    if not doctor:
        raise ToolError('Ese médico no existe. Usa un id de listar_medicos.')
    return doctor


def _id(args, key):
    value = args.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or not 0 < value < 2 ** 31:
        raise ToolError(f'{key} debe ser un id de la lista.')
    return value


def _date(value) -> date:
    try:
        return datetime.strptime(value, '%Y-%m-%d').date()
    except (TypeError, ValueError):
        raise ToolError('La fecha debe tener el formato AAAA-MM-DD.')


def _doctors():
    from app.models import DoctorProfile, User
    return User.query.join(DoctorProfile).filter(User.role == 'doctor').order_by(User.id).all()


# --- Herramientas ---

def format_price(price) -> str:
    return '$' + f'{price:,.0f}'.replace(',', '.')


def _list_services(args, outcome):
    from app.models import Service
    return {'servicios': [
        {'id': s.id, 'nombre': s.name, 'precio': format_price(s.price), 'duracion_minutos': s.duration_minutes}
        for s in Service.query.order_by(Service.name).all()
    ]}


def _list_doctors(args, outcome):
    from app.models import WorkSchedule
    doctors = []
    for doctor in _doctors():
        week = {}
        ranges = WorkSchedule.query.filter_by(doctor_id=doctor.id, is_active=True) \
            .order_by(WorkSchedule.day_of_week, WorkSchedule.start_time).all()
        for r in ranges:
            week.setdefault(DAYS[r.day_of_week], []).append(f'{r.start_time:%H:%M} a {r.end_time:%H:%M}')
        doctors.append({
            'id': doctor.id, 'nombre': doctor.doctor_profile.name,
            'especialidad': doctor.doctor_profile.specialty,
            'horario': week or 'sin horario publicado',
        })
    return {'medicos': doctors}


def _sample(hours):
    """Hasta MAX_HOURS horas repartidas por la jornada, siempre con la primera y la última."""
    if len(hours) <= MAX_HOURS:
        return hours
    step = (len(hours) - 1) / (MAX_HOURS - 1)
    return [hours[round(i * step)] for i in range(MAX_HOURS)]


def _find_slots(args, outcome):
    service = _service(args)
    doctors = [_doctor(args)] if args.get('medico_id') is not None else _doctors()
    period = args.get('jornada')
    if period not in (None, 'manana', 'tarde'):
        raise ToolError('jornada debe ser manana o tarde.')

    now = clinic_now()
    last = last_bookable_date(now)
    start = max(_date(args['desde']), now.date()) if args.get('desde') else now.date()
    if start > last:
        raise ToolError(f'En línea solo se reserva hasta el {last.isoformat()}.')

    found = []
    for offset in range(SEARCH_DAYS):
        day = start + timedelta(days=offset)
        if day > last or len(found) == MAX_DAYS:
            break
        options = []
        for doctor in doctors:
            hours = get_available_slots(doctor.id, day, service.duration_minutes, now=now)
            morning = _sample([h for h in hours if h < '12:00']) if period != 'tarde' else []
            afternoon = _sample([h for h in hours if h >= '12:00']) if period != 'manana' else []
            if morning or afternoon:
                options.append({'medico_id': doctor.id, 'medico': doctor.doctor_profile.name,
                                'horas': morning + afternoon})
        if options:
            found.append({'fecha': day.isoformat(), 'dia': DAYS[day.weekday()], 'opciones': options})
    if not found:
        return {'dias': [], 'nota': f'Sin cupos en los {SEARCH_DAYS} días siguientes al {start.isoformat()} '
                                    f'(en línea se reserva hasta el {last.isoformat()}).'}
    return {'servicio': service.name, 'dias': found}


def _booking_link(args, outcome):
    day, hour = args.get('fecha'), args.get('hora')
    if bool(day) != bool(hour):
        raise ToolError('fecha y hora van juntas: envía las dos o ninguna.')
    query, chosen = {}, {}
    if args.get('servicio_id') is not None or day:
        service = _service(args)
        query['service'], chosen['servicio'] = service.id, service.name
    if args.get('medico_id') is not None or day:
        doctor = _doctor(args)
        query['doctor'], chosen['medico'] = doctor.id, doctor.doctor_profile.name
    if day:
        try:
            start = datetime.combine(_date(day), datetime.strptime(hour, '%H:%M').time())
        except (TypeError, ValueError):
            raise ToolError('La hora debe tener el formato HH:MM.')
        error = validate_booking(doctor.id, service, start)
        if error:
            raise ToolError(f'{error[0]}. Ofrece otra hora con buscar_cupos.')
        query['date'], query['time'] = f'{start:%Y-%m-%d}', f'{start:%H:%M}'
        chosen['cuando'] = f'{DAYS[start.weekday()]} {start:%Y-%m-%d} a las {start:%H:%M}'
    outcome.link = settings.site_url('/reservar' + (f'?{urlencode(query)}' if query else ''))
    return {'boton_listo': True, **chosen, 'nota': 'La cita no queda reservada hasta terminarla en la web.'}


def _handoff(args, outcome):
    reason = args.get('motivo')
    logger.info('Bot de WhatsApp: pasa a una persona (%s)', reason if reason in HANDOFF_REASONS else 'otro')
    outcome.handoff = True
    return {'contacto': current_app.config['WHATSAPP_HANDOFF_CONTACT']}


def _emergency(args, outcome):
    outcome.emergency = True
    return {'enviado': True}


_HANDLERS = {
    'listar_servicios': _list_services,
    'listar_medicos': _list_doctors,
    'buscar_cupos': _find_slots,
    'enlace_reserva': _booking_link,
    'pasar_a_persona': _handoff,
    'avisar_urgencia': _emergency,
}
