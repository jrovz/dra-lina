"""
Servicios de lógica de reservas.
"""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from flask import current_app


def clinic_now():
    """Hora actual en la zona de la clínica, naive (igual que se guardan las citas)."""
    return datetime.now(ZoneInfo(current_app.config['CLINIC_TIMEZONE'])).replace(tzinfo=None)


def closed_reason(doctor_id, day):
    """Por qué el médico no atiende ese día: ('bloqueo' | 'festivo', detalle), o None si atiende."""
    from app.extensions import db
    from app.models import DoctorProfile, ScheduleBlock
    from app.services.business_days import holiday_name

    block = ScheduleBlock.query.filter(
        db.or_(ScheduleBlock.doctor_id == doctor_id, ScheduleBlock.doctor_id.is_(None)),
        ScheduleBlock.start_date <= day,
        ScheduleBlock.end_date >= day,
    ).first()
    if block:
        return 'bloqueo', block.reason
    holiday = holiday_name(day)
    if holiday:
        profile = DoctorProfile.query.filter_by(user_id=doctor_id).first()
        if not (profile and profile.works_holidays):
            return 'festivo', holiday
    return None


def _busy_intervals(doctor_id, start, end, exclude_id=None):
    """Intervalos ocupados por citas no canceladas que se cruzan con [start, end)."""
    from app.models import Appointment, AppointmentStatus

    appointments = Appointment.query.filter(
        Appointment.doctor_id == doctor_id,
        Appointment.status != AppointmentStatus.CANCELLED,
        Appointment.start_time < end,
        Appointment.start_time >= start - timedelta(hours=24),  # ninguna cita dura más de un día
    ).all()
    intervals = []
    for appt in appointments:
        if appt.id == exclude_id:
            continue
        duration = appt.service.duration_minutes if appt.service else 30
        appt_end = appt.start_time + timedelta(minutes=duration)
        if appt_end > start:
            intervals.append((appt.start_time, appt_end))
    return intervals


def get_available_slots(doctor_id, date_obj, duration_minutes, now=None, exclude_id=None):
    """
    Horas de inicio libres (HH:MM) de un médico en una fecha, en todas sus franjas del día.
    Omite las horas que ya pasaron, los festivos y las fechas bloqueadas.
    `exclude_id`: cita que se está moviendo y no cuenta como ocupada.
    """
    from app.models import WorkSchedule

    ranges = WorkSchedule.query.filter_by(
        doctor_id=doctor_id, day_of_week=date_obj.weekday(), is_active=True,
    ).order_by(WorkSchedule.start_time).all()
    if not ranges or closed_reason(doctor_id, date_obj):
        return []

    now = now or clinic_now()
    day_start = datetime.combine(date_obj, time.min)
    busy = _busy_intervals(doctor_id, day_start, day_start + timedelta(days=1), exclude_id)
    duration = timedelta(minutes=duration_minutes)
    slots = []
    for work_range in ranges:
        # La cita debe caber entera en la franja: no invade la pausa
        start = datetime.combine(date_obj, work_range.start_time)
        end_work = datetime.combine(date_obj, work_range.end_time)
        while start + duration <= end_work:
            end = start + duration
            if start > now and not any(start < b_end and end > b_start for b_start, b_end in busy):
                slots.append(start.strftime('%H:%M'))
            start += timedelta(minutes=15)
    return slots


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
    end_time = start_time + timedelta(minutes=duration_minutes)
    return not _busy_intervals(doctor_id, start_time, end_time, exclude_id)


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
