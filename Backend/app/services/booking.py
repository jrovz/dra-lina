"""
Servicios de lógica de reservas.
"""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from flask import current_app


def clinic_now():
    """Hora actual en la zona de la clínica, naive (igual que se guardan las citas)."""
    return datetime.now(ZoneInfo(current_app.config['CLINIC_TIMEZONE'])).replace(tzinfo=None)


def get_available_slots(doctor_id, date_obj, duration_minutes, now=None):
    """
    Genera una lista de horarios de inicio disponibles (formato HH:MM)
    para un doctor y fecha específicos. Omite las horas que ya pasaron.
    """
    from app.models import Appointment, AppointmentStatus, WorkSchedule

    day_of_week = date_obj.weekday()

    schedule = WorkSchedule.query.filter_by(
        doctor_id=doctor_id,
        day_of_week=day_of_week,
        is_active=True
    ).first()

    if not schedule:
        return []

    start_work = datetime.combine(date_obj, schedule.start_time)
    end_work = datetime.combine(date_obj, schedule.end_time)

    appointments = Appointment.query.filter(
        Appointment.doctor_id == doctor_id,
        Appointment.status != AppointmentStatus.CANCELLED,
        Appointment.start_time >= start_work,
        Appointment.start_time < end_work
    ).all()

    now = now or clinic_now()
    available_slots = []
    current_time = start_work
    delta_15min = timedelta(minutes=15)
    service_duration = timedelta(minutes=duration_minutes)

    while current_time + service_duration <= end_work:
        proposed_start = current_time
        proposed_end = current_time + service_duration

        is_free = True

        for appt in appointments:
            existing_duration = appt.service.duration_minutes if appt.service else 30
            appt_end = appt.start_time + timedelta(minutes=existing_duration)

            if (proposed_start < appt_end) and (proposed_end > appt.start_time):
                is_free = False
                break

        if is_free and proposed_start > now:
            available_slots.append(proposed_start.strftime('%H:%M'))

        current_time += delta_15min

    return available_slots


def last_bookable_date(now=None):
    """Último día que se puede reservar en línea."""
    now = now or clinic_now()
    return now.date() + timedelta(days=current_app.config['BOOKING_MAX_DAYS_AHEAD'])


def reached_booking_limit(patient_id, now=None):
    """El paciente ya tiene el máximo de citas futuras activas que admite la reserva en línea."""
    from app.models import Appointment
    from app.services.retention import ACTIVE_APPOINTMENT_STATUSES

    active = Appointment.query.filter(
        Appointment.patient_id == patient_id,
        Appointment.status.in_(ACTIVE_APPOINTMENT_STATUSES),
        Appointment.start_time > (now or clinic_now()),
    ).count()
    return active >= current_app.config['BOOKING_MAX_ACTIVE_PER_PATIENT']


def check_availability(doctor_id, start_time, duration_minutes, exclude_id=None):
    """
    Verifica que el médico no tenga otra cita (no cancelada) que se solape.
    `exclude_id`: cita que se está modificando y no cuenta contra sí misma.
    """
    from app.models import Appointment, AppointmentStatus

    end_time = start_time + timedelta(minutes=duration_minutes)
    window_start = start_time - timedelta(hours=24)  # ninguna cita dura más de un día

    overlapping = Appointment.query.filter(
        Appointment.doctor_id == doctor_id,
        Appointment.status != AppointmentStatus.CANCELLED,
        Appointment.start_time < end_time,
        Appointment.start_time >= window_start,
    ).all()

    for appt in overlapping:
        if appt.id == exclude_id:
            continue
        existing_duration = appt.service.duration_minutes if appt.service else 30
        appt_end = appt.start_time + timedelta(minutes=existing_duration)

        if start_time < appt_end and end_time > appt.start_time:
            return False

    return True


def validate_booking(doctor_id, service, start_time, now=None):
    """
    Reglas de negocio de una reserva pública. Devuelve (mensaje, status) si no es válida, o None.
    """
    from app.extensions import db
    from app.models import User

    now = now or clinic_now()
    doctor = db.session.get(User, doctor_id)
    if not doctor or doctor.role != 'doctor':
        return 'Médico no encontrado', 404
    if start_time <= now:
        return 'La cita debe ser en una fecha y hora futuras', 400
    last_day = last_bookable_date(now)
    if start_time.date() > last_day:
        return f'Solo se puede reservar en línea hasta el {last_day:%d/%m/%Y}', 400
    slots = get_available_slots(doctor_id, start_time.date(), service.duration_minutes, now=now)
    if start_time.strftime('%H:%M') not in slots:
        return 'El horario seleccionado no está disponible', 409
    return None
