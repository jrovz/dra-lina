"""
Datos de ejemplo para desarrollo y pruebas e2e.

Uso (desde Backend/, con FLASK_ENV=development en .env):
    python seed_data.py

Es idempotente: se puede ejecutar varias veces sin duplicar datos.
Se niega a ejecutarse con la configuración de producción, y con una base que no sea
SQLite salvo que se pase --allow-non-sqlite.
Los médicos de ejemplo se crean con contraseñas aleatorias que no se muestran:
no están pensados para iniciar sesión. El administrador se crea con `flask create-admin`.
"""
import os
import secrets
import sys
from datetime import datetime, time, timedelta

from werkzeug.security import generate_password_hash

SERVICES = [
    {'name': 'Consulta de medicina general', 'duration_minutes': 30, 'price': 80000},
    {'name': 'Ecografía clínica', 'duration_minutes': 45, 'price': 95000},
    {'name': 'Control de crecimiento y desarrollo', 'duration_minutes': 30, 'price': 75000},
    {'name': 'Teleconsulta', 'duration_minutes': 20, 'price': 60000},
]

DOCTORS = [
    {
        'username': 'dra.lina', 'name': 'Dra. Lina', 'specialty': 'Salud Familiar y Ecografía Clínica',
        'color': '#0f766e',
        'bio': 'Médico general, especialista en Salud Familiar y máster en Ecografía Clínica.',
        # día (0=lunes) -> (inicio, fin)
        'schedule': {0: ('08:00', '12:00'), 1: ('08:00', '12:00'), 2: ('14:00', '18:00'),
                     3: ('08:00', '12:00'), 4: ('08:00', '12:00')},
    },
    {
        'username': 'dr.ejemplo', 'name': 'Dr. Andrés Ejemplo', 'specialty': 'Pediatría',
        'color': '#b45309',
        'bio': 'Control de niño sano, vacunación y consulta pediátrica general.',
        'schedule': {0: ('14:00', '18:00'), 2: ('08:00', '12:00'), 4: ('14:00', '18:00')},
    },
]

POSTS = [
    {
        'title': 'Cómo preparar la primera consulta prenatal',
        'slug': 'primera-consulta-prenatal',
        'category': 'Embarazo',
        'content': '<p>La primera consulta prenatal es el mejor momento para resolver dudas.</p>'
                   '<h2>Qué llevar</h2><ul><li>Exámenes previos</li><li>Lista de medicamentos</li>'
                   '<li>Fecha de la última menstruación</li></ul>',
    },
    {
        'title': 'Vacunas en el primer año de vida',
        'slug': 'vacunas-primer-ano',
        'category': 'Pediatría',
        'content': '<p>El esquema de vacunación protege a tu bebé de enfermedades graves.</p>'
                   '<h2>Recomendaciones</h2><p>Lleva siempre el carné de vacunación a cada control.</p>',
    },
    {
        'title': 'Hábitos para cuidar la presión arterial',
        'slug': 'habitos-presion-arterial',
        'category': 'Adultos',
        'content': '<p>Pequeños cambios diarios ayudan a mantener la presión arterial en rango.</p>'
                   '<ul><li>Reducir la sal</li><li>Caminar 30 minutos al día</li>'
                   '<li>Dormir bien</li></ul>',
    },
]

PATIENTS = [
    {'name': 'Paciente Demo Uno', 'document_id': 'DEMO-0001', 'phone': '3000000001', 'age': 34},
    # Menor de edad: sin celular propio; el contacto es su responsable legal
    {'name': 'Paciente Demo Dos', 'document_id': 'DEMO-0002', 'phone': None, 'age': 8,
     'guardian': {'full_name': 'Acudiente Demo', 'document_type': 'CC', 'document_number': 'DEMO-9002',
                  'relationship': 'madre', 'phone': '3000000002'}},
]


def _get_or_create(model, lookup, **values):
    from app.extensions import db
    instance = model.query.filter_by(**lookup).first()
    if instance:
        return instance, False
    instance = model(**lookup, **values)
    db.session.add(instance)
    db.session.flush()
    return instance, True


def _next_weekday(start, weekday):
    days_ahead = (weekday - start.weekday()) % 7 or 7
    return start + timedelta(days=days_ahead)


def seed():
    from app.extensions import db
    from app.models import (
        Appointment, BlogPost, DoctorProfile, LegalGuardian, Patient, Service, User, WorkSchedule
    )

    created = {'servicios': 0, 'médicos': 0, 'horarios': 0, 'artículos': 0, 'pacientes': 0, 'citas': 0}

    services = []
    for data in SERVICES:
        service, new = _get_or_create(Service, {'name': data['name']},
                                      duration_minutes=data['duration_minutes'], price=data['price'])
        services.append(service)
        created['servicios'] += new

    doctors = []
    for data in DOCTORS:
        user, new = _get_or_create(
            User, {'username': data['username']}, role='doctor',
            password_hash=generate_password_hash(secrets.token_urlsafe(24)),
        )
        if user.role != 'doctor':
            sys.exit(f"El usuario '{data['username']}' ya existe con rol '{user.role}'. No se modifica.")
        created['médicos'] += new
        _get_or_create(DoctorProfile, {'user_id': user.id}, name=data['name'],
                       specialty=data['specialty'], color=data['color'], bio=data['bio'])
        for day, (start, end) in data['schedule'].items():
            _, new = _get_or_create(
                WorkSchedule, {'doctor_id': user.id, 'day_of_week': day},
                start_time=time.fromisoformat(start), end_time=time.fromisoformat(end), is_active=True,
            )
            created['horarios'] += new
        doctors.append(user)

    author = User.query.filter_by(role='admin').first()
    for data in POSTS:
        _, new = _get_or_create(
            BlogPost, {'slug': data['slug']}, title=data['title'], content=data['content'],
            category=data['category'], is_published=True, author_id=author.id if author else None,
        )
        created['artículos'] += new

    for i, data in enumerate(PATIENTS):
        patient, new = _get_or_create(Patient, {'document_id': data['document_id']},
                                      name=data['name'], phone=data['phone'], age=data['age'])
        created['pacientes'] += new
        if new:
            # Una cita futura por paciente, en el primer horario del médico
            doctor = doctors[i % len(doctors)]
            day, (start, _) = next(iter(DOCTORS[i % len(DOCTORS)]['schedule'].items()))
            date = _next_weekday(datetime.now().date(), day)
            appt = Appointment(
                patient=patient, service_id=services[0].id, doctor_id=doctor.id,
                start_time=datetime.combine(date, time.fromisoformat(start)),
                is_minor='guardian' in data,
            )
            db.session.add(appt)
            if 'guardian' in data:
                db.session.add(LegalGuardian(appointment=appt, accompanies=True, **data['guardian']))
            created['citas'] += 1

    db.session.commit()
    return created


def main():
    from app import create_app

    env = os.getenv('FLASK_ENV', 'production')
    if env == 'production':
        sys.exit('seed_data.py no se ejecuta en producción. Usa FLASK_ENV=development.')

    app = create_app(env)
    db_uri = app.config['SQLALCHEMY_DATABASE_URI'] or ''
    if not db_uri.startswith('sqlite') and '--allow-non-sqlite' not in sys.argv:
        sys.exit('La base de datos no es SQLite. Si de verdad es una base de desarrollo, '
                 'vuelve a ejecutar con --allow-non-sqlite.')
    with app.app_context():
        created = seed()
    resumen = ', '.join(f'{k}: {v}' for k, v in created.items())
    print(f'Datos de ejemplo cargados ({resumen}).')
    print('Para crear el administrador: flask create-admin')


if __name__ == '__main__':
    main()
