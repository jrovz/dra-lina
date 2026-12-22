"""
Supresión de datos personales (Ley 1581): la que pide el titular desde el panel
y la automática por plazo de conservación (`flask purge-personal-data`).

Se conservan, sin identificar, las citas (estadística) y la constancia de que hubo
una autorización y se revocó.
"""
import calendar
from datetime import date, datetime, timezone

from sqlalchemy import func

from app.extensions import db

ANON_PATIENT_NAME = 'Paciente suprimido'
ANON_GUARDIAN_NAME = 'Responsable suprimido'
ACTIVE_APPOINTMENT_STATUSES = ('pendiente_confirmacion', 'confirmada')


def anonymize_patient(patient, now=None):
    """Reemplaza los datos identificativos del paciente y de sus responsables.

    Cancela las citas futuras activas y devuelve cuántas canceló. No hace commit.
    """
    from app.models import Appointment
    from app.services.booking import clinic_now

    now = now or datetime.now(timezone.utc)
    clinic_today = clinic_now()  # las citas se guardan en hora local de la clínica
    cancelled = 0
    for appt in Appointment.query.filter_by(patient_id=patient.id).all():
        if appt.status in ACTIVE_APPOINTMENT_STATUSES and appt.start_time >= clinic_today:
            appt.status = 'cancelada'
            cancelled += 1
        appt.booked_name = appt.contact_phone = appt.contact_email = None
        if appt.guardian:
            g = appt.guardian
            g.full_name = ANON_GUARDIAN_NAME
            g.document_number = f'SUPRIMIDO-{g.id}'
            g.phone = ''
            g.email = None
            g.relationship_detail = None
    for consent in patient.consents:
        if consent.revoked_at is None:
            consent.revoked_at = now
        consent.ip_hash = None
        consent.user_agent = None

    patient.name = ANON_PATIENT_NAME
    patient.document_id = f'SUPRIMIDO-{patient.id}'
    patient.phone = None
    patient.email = None
    patient.anonymized_at = now
    return cancelled


def subtract_months(day, months):
    """Resta meses a una fecha; si el día no existe en el mes destino, usa el último."""
    total = day.year * 12 + (day.month - 1) - months
    year, month = divmod(total, 12)
    month += 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def expired_patients(months, today=None):
    """Pacientes sin suprimir cuya última cita (o su registro, si no tiene citas)
    es anterior al plazo de conservación.

    Una cita futura ya deja al paciente dentro del plazo. Se excluyen además los que
    tienen una solicitud de datos abierta: suprimirlos en ese momento impediría atenderla.
    """
    from app.models import Appointment, DataRequest, Patient
    from app import privacy
    from app.services.booking import clinic_now

    today = today or clinic_now().date()
    cutoff = datetime.combine(subtract_months(today, months), datetime.min.time())

    last_appt = (
        db.session.query(Appointment.patient_id, func.max(Appointment.start_time).label('last'))
        .group_by(Appointment.patient_id)
        .subquery()
    )
    open_requests = db.session.query(DataRequest.patient_id).filter(
        DataRequest.patient_id.isnot(None),
        DataRequest.status.in_(privacy.REQUEST_OPEN_STATUSES),
    )
    # Patient.created_at está en UTC y last_appt en hora local: la diferencia de
    # unas horas no importa frente a un plazo de meses.
    return (
        Patient.query
        .outerjoin(last_appt, last_appt.c.patient_id == Patient.id)
        .filter(Patient.anonymized_at.is_(None))
        .filter(func.coalesce(last_appt.c.last, Patient.created_at) < cutoff)
        .filter(Patient.id.notin_(open_requests))
        .order_by(Patient.id)
        .all()
    ), cutoff


def purge_revoked_tokens(now=None):
    """Borra los JTI revocados cuyo token ya caducó. Devuelve cuántos borró. No hace commit."""
    from app.models import RevokedToken

    now = (now or datetime.now(timezone.utc)).replace(tzinfo=None)
    return RevokedToken.query.filter(RevokedToken.expires_at < now).delete(synchronize_session=False)
