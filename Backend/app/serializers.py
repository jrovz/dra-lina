"""
Marshmallow schemas for consistent API serialization.
"""
from marshmallow import Schema, fields
from app.security import sanitize_html


class PaginationSchema(Schema):
    page = fields.Integer()
    per_page = fields.Integer()
    total = fields.Integer()
    pages = fields.Integer()


class ServiceSchema(Schema):
    id = fields.Integer(dump_only=True)
    name = fields.String(required=True)
    duration_minutes = fields.Integer()
    price = fields.Float(required=True)


class DoctorSchema(Schema):
    id = fields.Integer(dump_only=True)
    username = fields.String()
    name = fields.String()
    specialty = fields.String()
    bio = fields.String()
    color = fields.String()


class BlogPostSchema(Schema):
    id = fields.Integer(dump_only=True)
    title = fields.String(required=True)
    slug = fields.String()
    # Se sanitiza también al leer, para cubrir contenido guardado antes del filtro.
    content = fields.Function(lambda post: sanitize_html(post.content))
    featured_image_url = fields.String()
    seo_keywords = fields.String()
    references = fields.String()
    category = fields.String()
    created_at = fields.DateTime(format='%Y-%m-%dT%H:%M:%S')
    updated_at = fields.DateTime(format='%Y-%m-%dT%H:%M:%S')
    is_published = fields.Boolean()
    reviewed_at = fields.DateTime(format='%Y-%m-%dT%H:%M:%S', allow_none=True)
    reviewed_by = fields.Function(
        lambda post: post.reviewed_by.username if post.reviewed_by else None
    )


class BlogPostListSchema(Schema):
    """Lightweight schema for list views (no content body)."""
    id = fields.Integer(dump_only=True)
    title = fields.String()
    slug = fields.String()
    featured_image_url = fields.String()
    category = fields.String()
    created_at = fields.DateTime(format='%Y-%m-%dT%H:%M:%S')
    is_published = fields.Boolean()


class AppointmentSchema(Schema):
    id = fields.Integer(dump_only=True)
    patient_name = fields.String()
    patient_id = fields.Integer()
    service_name = fields.String()
    doctor_id = fields.Integer(allow_none=True)
    doctor_name = fields.String()
    start_time = fields.DateTime(format='%Y-%m-%dT%H:%M:%S')
    status = fields.String()
    is_minor = fields.Boolean()
    patient_document = fields.String()
    # Contacto para confirmar la cita: el paciente, o su responsable legal si es menor
    contact_name = fields.String()
    contact_phone = fields.String(allow_none=True)
    contact_relationship = fields.String(allow_none=True)
    guardian_accompanies = fields.Boolean(allow_none=True)
    # Solo cuando lo escrito al reservar no coincide con la ficha del paciente
    booked_name = fields.String(allow_none=True)
    record_phone = fields.String(allow_none=True)
    # Paso manual a SICME (app/services/sicme.py)
    sicme_action = fields.String(allow_none=True)
    sicme_start_time = fields.DateTime(format='%Y-%m-%dT%H:%M:%S', allow_none=True)
    contact_email = fields.String(allow_none=True)
    contact_document = fields.String(allow_none=True)
    created_at = fields.DateTime(format='%Y-%m-%dT%H:%M:%S')


class PatientSchema(Schema):
    id = fields.Integer(dump_only=True)
    name = fields.String(required=True)
    document_id = fields.String(required=True)
    email = fields.String()
    phone = fields.String(required=True)
    age = fields.Integer(required=True)


class DashboardStatsSchema(Schema):
    appointments_today = fields.Integer()
    appointments_pending = fields.Integer()
    posts_published = fields.Integer()
    posts_draft = fields.Integer()
    doctors_count = fields.Integer()
    patients_count = fields.Integer()
    minors_today = fields.Integer()
    data_requests_open = fields.Integer()
    data_requests_overdue = fields.Integer()


# Singleton instances
service_schema = ServiceSchema()
services_schema = ServiceSchema(many=True)
doctor_schema = DoctorSchema()
doctors_schema = DoctorSchema(many=True)
post_schema = BlogPostSchema()
# El blog público no expone quién aprobó cada artículo (su usuario es un login del panel)
public_post_schema = BlogPostSchema(exclude=('reviewed_by', 'reviewed_at'))
posts_schema = BlogPostSchema(many=True)
post_list_schema = BlogPostListSchema(many=True)
appointment_schema = AppointmentSchema()
appointments_schema = AppointmentSchema(many=True)
patient_schema = PatientSchema()
dashboard_stats_schema = DashboardStatsSchema()
