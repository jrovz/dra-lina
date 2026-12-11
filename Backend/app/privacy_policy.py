"""
Política de Tratamiento de la Información (Ley 1581 de 2012, Decreto 1377 de 2013).

BORRADOR pendiente de revisión legal (docs/plan-habeas-data.md, fase A). El texto se
arma aquí para que la página /privacidad muestre siempre la misma versión que se
registra en cada autorización (PRIVACY_POLICY_VERSION). Al cambiar el texto, sube
la versión.
"""
import hashlib
import json

from flask import current_app

from app import privacy

PENDING = 'pendiente'


def _cfg(key):
    return (current_app.config.get(key) or '').strip()


def _p(text):
    return {'type': 'p', 'text': text}


def _ul(items):
    return {'type': 'ul', 'items': items}


def controller():
    return {
        'name': _cfg('PRIVACY_CONTROLLER_NAME') or PENDING,
        'document': _cfg('PRIVACY_CONTROLLER_DOCUMENT') or PENDING,
        'address': _cfg('PRIVACY_CONTACT_ADDRESS') or PENDING,
        'email': _cfg('PRIVACY_CONTACT_EMAIL') or PENDING,
        'phone': _cfg('PRIVACY_CONTACT_PHONE') or PENDING,
    }


def _sections(c):
    months = current_app.config.get('PATIENT_RETENTION_MONTHS', 24)
    log_days = current_app.config.get('LOG_RETENTION_DAYS', 90)
    backup_days = current_app.config.get('BACKUP_RETENTION_DAYS', 30)
    hosting = _cfg('PRIVACY_HOSTING_PROVIDER') or PENDING
    deadlines, extensions = privacy.REQUEST_DEADLINES, privacy.REQUEST_EXTENSIONS
    return [
        {'id': 'responsable', 'title': 'Responsable del tratamiento', 'blocks': [
            _p(f"{c['name']}, médica, identificada con {c['document']}, es la responsable del tratamiento "
               'de los datos personales que se recogen en este sitio web y en su consultorio.'),
            _ul([f"Dirección: {c['address']}", f"Correo para temas de datos personales: {c['email']}",
                 f"Teléfono: {c['phone']}"]),
        ]},
        {'id': 'datos', 'title': 'Qué datos recogemos', 'blocks': [
            _ul([
                'Del paciente: nombre completo, número de documento, edad, celular y, si lo da, correo electrónico.',
                'De la cita: servicio, médico, fecha y hora. El servicio elegido puede revelar información de '
                'salud, por eso lo tratamos como dato sensible.',
                'Si el paciente es menor de edad: nombre, documento, parentesco, celular y correo del '
                'representante legal que lo acompaña.',
                'Prueba de la autorización: versión de esta política, fecha y hora, qué autorizó, la dirección '
                'IP cifrada (no se guarda tal cual) y el navegador usado.',
                'Si ejerce sus derechos: los datos de la solicitud y de la respuesta.',
            ]),
            _p('Este sitio no guarda la historia clínica. La historia clínica se rige por sus propias normas '
               '(Resolución 1995 de 1999) y se maneja en el consultorio.'),
        ]},
        {'id': 'finalidades', 'title': 'Para qué los usamos', 'blocks': [
            _ul([
                'Agendar, confirmar, reprogramar y gestionar sus citas.',
                'Contactarlo sobre su cita.',
                'Enviarle recordatorios por WhatsApp o correo, solo si lo autoriza aparte.',
                'Atender sus consultas y reclamos sobre sus datos.',
                'Cumplir obligaciones legales y atender requerimientos de autoridades competentes.',
                'Elaborar estadísticas del consultorio sin identificar a nadie.',
            ]),
            _p('No vendemos ni cedemos sus datos, y no los usamos para publicidad.'),
        ]},
        {'id': 'sensibles', 'title': 'Datos sensibles', 'blocks': [
            _p('Los datos relacionados con su salud son sensibles (Ley 1581, artículos 5 y 6). Responder las '
               'preguntas sobre datos sensibles es facultativo: no está obligado a autorizar su tratamiento. '
               'Si no desea autorizarlo en línea, puede agendar su cita por teléfono.'),
        ]},
        {'id': 'menores', 'title': 'Niñas, niños y adolescentes', 'blocks': [
            _p('Los datos de menores de edad se tratan respetando su interés superior y sus derechos '
               'fundamentales (Ley 1581, artículo 7, y Decreto 1377 de 2013, artículo 12). La autorización la '
               'otorga su representante legal, que declara acompañarlo a la consulta, y queda registrada con '
               'sus datos.'),
        ]},
        {'id': 'derechos', 'title': 'Sus derechos', 'blocks': [
            _p('Como titular de los datos, o como representante legal de un menor, usted puede:'),
            _ul([
                'Conocer, actualizar y rectificar sus datos.',
                'Pedir prueba de la autorización que otorgó.',
                'Ser informado sobre el uso que se ha dado a sus datos.',
                'Revocar la autorización y pedir que se supriman sus datos, cuando no exista un deber legal '
                'o contractual de conservarlos.',
                'Acceder gratuitamente a sus datos.',
                'Presentar quejas ante la Superintendencia de Industria y Comercio (SIC), después de haber '
                'agotado el trámite de consulta o reclamo ante nosotros.',
            ]),
        ]},
        {'id': 'procedimiento', 'title': 'Cómo ejercer sus derechos', 'blocks': [
            _p(f"Puede hacerlo con el formulario «Tus datos personales» de este sitio, escribiendo a {c['email']} "
               f"o llamando al {c['phone']}. Recibirá un número de radicado. Antes de entregar información "
               'verificamos la identidad de quien la pide.'),
            _ul([
                f"Consultas (conocer sus datos o la autorización): respuesta en máximo {deadlines['consulta']} "
                f"días hábiles, prorrogables por {extensions['consulta']} días hábiles más, informándole el motivo.",
                f"Reclamos (actualizar, rectificar, revocar, suprimir o presentar una queja): respuesta en máximo "
                f"{deadlines['reclamo']} días hábiles, prorrogables por {extensions['reclamo']} días hábiles más, "
                'informándole el motivo.',
                'Si un reclamo está incompleto, le pediremos completarlo dentro de los 5 días siguientes. Si pasan '
                '2 meses sin respuesta suya, se entiende que desistió.',
            ]),
            _p('Los plazos se cuentan desde el día hábil siguiente a la recepción, sin sábados, domingos ni '
               'festivos.'),
        ]},
        {'id': 'seguridad', 'title': 'Seguridad', 'blocks': [
            _ul([
                'La información viaja cifrada entre su navegador y el servidor.',
                'Solo el personal autorizado del consultorio accede al panel de administración, con usuario y '
                'contraseña.',
                'Las acciones sobre datos de pacientes quedan registradas, sin copiar sus datos personales en el '
                'registro.',
                'Hacemos copias de seguridad diarias y cifradas de la base de datos.',
                'Tenemos un procedimiento para atender incidentes de seguridad; si uno afecta sus datos, se lo '
                'informaremos y lo reportaremos a la Superintendencia de Industria y Comercio.',
            ]),
        ]},
        {'id': 'encargados', 'title': 'Quién más trata sus datos', 'blocks': [
            _p(f'El sitio está alojado en un servidor contratado con {hosting}, que actúa como encargado del '
               'tratamiento y solo puede usar los datos para prestar ese servicio. Si el servidor está fuera '
               'de Colombia, se ubica en un país con un nivel adecuado de protección de datos o con las '
               'garantías que exige la ley.'),
        ]},
        {'id': 'conservacion', 'title': 'Cuánto tiempo los conservamos', 'blocks': [
            _p(f'Conservamos sus datos mientras sean necesarios para las finalidades descritas. Si un paciente '
               f'no tiene citas durante {months} meses, sus datos de contacto se anonimizan. La prueba de las '
               'autorizaciones y de las solicitudes atendidas se conserva para demostrar el cumplimiento de la ley.'),
            _ul([
                f'Los registros técnicos del servidor, que incluyen la dirección IP, se borran a los {log_days} días.',
                f'Las copias de seguridad se borran a los {backup_days} días. Cuando suprimimos sus datos, también '
                f'desaparecen de las copias en ese plazo, a medida que las copias antiguas se eliminan.',
            ]),
        ]},
        {'id': 'cambios', 'title': 'Cambios en esta política', 'blocks': [
            _p('Cada versión de esta política tiene un número y una fecha de vigencia, y cada autorización '
               'registra la versión que se aceptó. Si cambian las finalidades del tratamiento, le pediremos '
               'una nueva autorización.'),
        ]},
    ]


def policy_payload():
    version = privacy.policy_version()
    c = controller()
    sections = _sections(c)
    effective = _cfg('PRIVACY_EFFECTIVE_DATE') or None
    # Huella del texto publicado: permite demostrar qué texto tenía cada versión
    content_hash = hashlib.sha256(json.dumps(
        {'version': version, 'sections': sections}, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    return {
        'version': version,
        'is_draft': 'borrador' in version,
        'effective_date': effective,
        'controller': c,
        'missing': [k for k, v in c.items() if v == PENDING]
                   + ([] if _cfg('PRIVACY_HOSTING_PROVIDER') else ['hosting_provider'])
                   + ([] if effective else ['effective_date']),
        'sections': sections,
        'content_hash': content_hash,
    }
