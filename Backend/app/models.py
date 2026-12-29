"""
Modelos de SQLAlchemy para la aplicación de la Dra. Lina.
"""
from datetime import datetime, timezone
from .extensions import db


class AppointmentStatus:
    PENDING = 'pendiente_confirmacion'
    CONFIRMED = 'confirmada'
    CANCELLED = 'cancelada'
    COMPLETED = 'completada'
    NO_SHOW = 'no_asistio'

    ALL = [PENDING, CONFIRMED, CANCELLED, COMPLETED, NO_SHOW]


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=True)
    role = db.Column(db.String(20), default='doctor')  # mínimo privilegio; los admin se crean con `flask create-admin`
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))


class Patient(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    document_id = db.Column(db.String(30), unique=True, nullable=False)
    email = db.Column(db.String(120), nullable=True)
    # Opcional solo para menores: el contacto es el del responsable legal (LegalGuardian)
    phone = db.Column(db.String(20), nullable=True)
    age = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
    # Supresión (Ley 1581): los datos identificativos se reemplazan y se marca la fecha
    anonymized_at = db.Column(db.DateTime, nullable=True)
    appointments = db.relationship('Appointment', backref='patient', lazy=True)


class Service(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    duration_minutes = db.Column(db.Integer, default=30)
    price = db.Column(db.Float, nullable=False)


class Appointment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('patient.id'), nullable=False)
    service_id = db.Column(db.Integer, db.ForeignKey('service.id'), nullable=False)
    start_time = db.Column(db.DateTime, nullable=False)
    status = db.Column(db.String(50), default=AppointmentStatus.PENDING)
    confirmation_token = db.Column(db.String(500))
    doctor_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    doctor = db.relationship('User', foreign_keys=[doctor_id], backref='doctor_appointments')
    service = db.relationship('Service')
    # Señal explícita de quien reserva: la cita es para un menor de edad. Vive en la
    # cita (no en el paciente) porque el paciente cumple años.
    is_minor = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    guardian = db.relationship('LegalGuardian', backref='appointment', uselist=False)
    # Lo que escribió quien reservó. La reserva pública no modifica la ficha de un paciente
    # existente (OWASP-A01-002): el panel compara estos datos con los de la ficha.
    booked_name = db.Column(db.String(100), nullable=True)
    contact_phone = db.Column(db.String(20), nullable=True)
    contact_email = db.Column(db.String(120), nullable=True)
    # Lo que el consultorio ya registró a mano en SICME (sin API ni importación): hora y
    # médico con los que quedó allá. Vacío = no está. Ver app/services/sicme.py.
    sicme_start_time = db.Column(db.DateTime, nullable=True)
    sicme_doctor_id = db.Column(db.Integer, nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        # Un médico no puede tener dos citas activas que empiecen a la misma hora
        db.Index(
            'uq_appointment_doctor_start_active', 'doctor_id', 'start_time', unique=True,
            postgresql_where=db.text("status != 'cancelada'"),
            sqlite_where=db.text("status != 'cancelada'"),
        ),
    )


class LegalGuardian(db.Model):
    """Padre, madre o representante legal que acompaña a un menor a una cita.

    Uno por cita: quien acompaña puede cambiar de una visita a otra. Es titular de
    sus propios datos (Ley 1581): entra en exportación, rectificación y supresión.
    """
    DOCUMENT_TYPES = ('CC', 'CE', 'PA', 'PPT')
    RELATIONSHIPS = ('madre', 'padre', 'tutor_legal', 'otro_representante')

    id = db.Column(db.Integer, primary_key=True)
    appointment_id = db.Column(db.Integer, db.ForeignKey('appointment.id'), nullable=False, unique=True)
    full_name = db.Column(db.String(100), nullable=False)
    document_type = db.Column(db.String(5), nullable=False)
    document_number = db.Column(db.String(30), nullable=False)
    relationship = db.Column(db.String(30), nullable=False)
    relationship_detail = db.Column(db.String(60), nullable=True)
    phone = db.Column(db.String(20), nullable=False)
    email = db.Column(db.String(120), nullable=True)
    accompanies = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))


class ConsentRecord(db.Model):
    """Prueba de la autorización de tratamiento de datos (Ley 1581 art. 9).

    Nunca se sobrescribe: cada reserva crea un registro. Revocar llena revoked_at.
    """
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('patient.id'), nullable=False, index=True)
    appointment_id = db.Column(db.Integer, db.ForeignKey('appointment.id'), nullable=True)
    policy_version = db.Column(db.String(40), nullable=False)
    scope_general = db.Column(db.Boolean, nullable=False)
    scope_sensitive = db.Column(db.Boolean, nullable=False)
    scope_reminders = db.Column(db.Boolean, nullable=False, default=False)
    granted_by = db.Column(db.String(20), nullable=False)  # 'titular' | 'representante'
    guardian_id = db.Column(db.Integer, db.ForeignKey('legal_guardian.id'), nullable=True)
    ip_hash = db.Column(db.String(64), nullable=True)
    user_agent = db.Column(db.String(200), nullable=True)
    text_hash = db.Column(db.String(64), nullable=False)
    # Cómo se obtuvo (privacy.CONSENT_CHANNELS) y, si no fue en la web, qué usuario del panel la registró
    channel = db.Column(db.String(20), nullable=False, default='web', server_default='web')
    recorded_by_id = db.Column(db.Integer, nullable=True)
    granted_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    revoked_at = db.Column(db.DateTime, nullable=True)

    patient = db.relationship('Patient', backref='consents')
    appointment = db.relationship('Appointment', backref='consents')
    guardian = db.relationship('LegalGuardian')


class DataRequest(db.Model):
    """Solicitud de un titular sobre sus datos (Ley 1581 arts. 14 y 15).

    Las consultas se responden en 10 días hábiles y los reclamos en 15, con una
    prórroga posible (5 y 8 días hábiles). La fecha límite se guarda al radicar.
    """
    id = db.Column(db.Integer, primary_key=True)
    radicado = db.Column(db.String(20), unique=True, nullable=True)  # HD-2026-0001, se asigna al crear
    type = db.Column(db.String(30), nullable=False)
    status = db.Column(db.String(20), nullable=False, default='recibida', server_default='recibida', index=True)
    requester_name = db.Column(db.String(100), nullable=False)
    requester_document = db.Column(db.String(30), nullable=False)
    acting_as = db.Column(db.String(20), nullable=False)  # 'titular' | 'representante'
    on_behalf_of = db.Column(db.String(100), nullable=True)  # nombre del menor o representado
    contact_channel = db.Column(db.String(10), nullable=False)  # 'email' | 'phone'
    contact_value = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text, nullable=True)
    policy_version = db.Column(db.String(40), nullable=False)
    ip_hash = db.Column(db.String(64), nullable=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('patient.id'), nullable=True, index=True)
    received_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    due_date = db.Column(db.Date, nullable=False)  # día hábil límite, en el calendario de la clínica
    extended_at = db.Column(db.DateTime, nullable=True)
    extension_reason = db.Column(db.Text, nullable=True)
    responded_at = db.Column(db.DateTime, nullable=True)
    response_summary = db.Column(db.Text, nullable=True)

    patient = db.relationship('Patient', backref='data_requests')


class BlogPost(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    slug = db.Column(db.String(220), unique=True, nullable=True)
    content = db.Column(db.Text, nullable=False)
    featured_image_url = db.Column(db.String(500))
    seo_keywords = db.Column(db.String(300))
    references = db.Column(db.Text)
    category = db.Column(db.String(100), nullable=True)
    author_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
    # Nace como borrador: publicar exige que una persona confirme que revisó el contenido
    is_published = db.Column(db.Boolean, default=False)
    # Quién aprobó la publicación y cuándo (vacío en artículos publicados antes de esta regla)
    reviewed_by_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    reviewed_at = db.Column(db.DateTime, nullable=True)
    reviewed_by = db.relationship('User', foreign_keys=[reviewed_by_id])


class DoctorProfile(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    name = db.Column(db.String(100), nullable=False, default='Doctor')
    specialty = db.Column(db.String(100), nullable=False)
    bio = db.Column(db.Text)
    color = db.Column(db.String(20), default='#3b82f6')
    # Los festivos nacionales se cierran salvo para quien atienda en festivo
    works_holidays = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    user = db.relationship('User', backref=db.backref('doctor_profile', uselist=False))


class WorkSchedule(db.Model):
    """Una franja de atención. Un médico puede tener varias el mismo día (mañana y tarde)."""
    id = db.Column(db.Integer, primary_key=True)
    doctor_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    day_of_week = db.Column(db.Integer, nullable=False)
    start_time = db.Column(db.Time, nullable=False)
    end_time = db.Column(db.Time, nullable=False)
    is_active = db.Column(db.Boolean, default=True)
    doctor = db.relationship('User', backref='work_schedules')


class ScheduleBlock(db.Model):
    """Días completos sin atención (vacaciones, congresos). Sin médico = todo el consultorio."""
    id = db.Column(db.Integer, primary_key=True)
    doctor_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)  # incluido
    reason = db.Column(db.String(100), nullable=True)  # solo para el panel
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    doctor = db.relationship('User')


class RevokedToken(db.Model):
    """JTI de tokens JWT revocados (logout). Persistente y compartido entre workers."""
    id = db.Column(db.Integer, primary_key=True)
    jti = db.Column(db.String(36), unique=True, nullable=False, index=True)
    token_type = db.Column(db.String(10), nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    @classmethod
    def is_revoked(cls, jti):
        return db.session.query(cls.id).filter_by(jti=jti).first() is not None
