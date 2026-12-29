"""
Paso manual de las citas de la web a SICME, el sistema de historia clínica del consultorio.

SICME no documenta una API de agenda ni la carga de citas desde un archivo, así que alguien
las escribe allá. Aquí solo se lleva la cuenta de qué falta por registrar, mover o cancelar.
"""
from datetime import datetime

from sqlalchemy import and_, or_

from app.services.retention import ACTIVE_APPOINTMENT_STATUSES

REGISTER, MOVE, CANCEL = 'registrar', 'mover', 'cancelar'


def _today_start():
    from app.services.booking import clinic_now
    return datetime.combine(clinic_now().date(), datetime.min.time())


def pending_action(appt):
    """Qué falta hacer en SICME con esta cita, o None. Las de días pasados ya no se piden."""
    in_sicme = appt.sicme_start_time is not None
    latest = max(appt.start_time, appt.sicme_start_time) if in_sicme else appt.start_time
    if latest < _today_start():
        return None
    if appt.status in ACTIVE_APPOINTMENT_STATUSES:
        if not in_sicme:
            return REGISTER
        if (appt.sicme_start_time, appt.sicme_doctor_id) != (appt.start_time, appt.doctor_id):
            return MOVE
    elif appt.status == 'cancelada' and in_sicme:
        return CANCEL
    return None


def pending_filter():
    """La misma regla que pending_action, para consultar la base."""
    from app.models import Appointment as A

    today = _today_start()
    return and_(
        or_(A.start_time >= today, A.sicme_start_time >= today),
        or_(
            and_(A.status.in_(ACTIVE_APPOINTMENT_STATUSES), or_(
                A.sicme_start_time.is_(None),
                A.sicme_start_time != A.start_time,
                A.sicme_doctor_id.is_distinct_from(A.doctor_id),
            )),
            and_(A.status == 'cancelada', A.sicme_start_time.isnot(None)),
        ),
    )


def clear(appt):
    appt.sicme_start_time = appt.sicme_doctor_id = None


def mark_synced(appt):
    """SICME quedó igual que la web. No hace commit."""
    if appt.status == 'cancelada':
        clear(appt)
    else:
        appt.sicme_start_time, appt.sicme_doctor_id = appt.start_time, appt.doctor_id
