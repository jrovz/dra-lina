"""
Comandos de consola: `flask create-admin` y `flask purge-personal-data`.
"""
import os

import click
from werkzeug.security import generate_password_hash

MIN_PASSWORD_LENGTH = 12


def register_cli(app):
    @app.cli.command('create-admin')
    @click.option('--username', prompt='Usuario', help='Nombre de usuario del administrador.')
    @click.option('--email', default=None, help='Email (opcional).')
    @click.option('--reset-password', is_flag=True,
                  help='Si el usuario ya existe, cambia su contraseña en lugar de fallar.')
    def create_admin(username, email, reset_password):
        """Crea un usuario administrador (o cambia su contraseña con --reset-password).

        La contraseña se pide de forma oculta. Para uso no interactivo (CI, e2e),
        se puede pasar en la variable de entorno ADMIN_PASSWORD.
        """
        from app.extensions import db
        from app.models import User

        username = username.strip()
        if not username:
            raise click.ClickException('El usuario no puede estar vacío.')

        password = os.getenv('ADMIN_PASSWORD') or click.prompt(
            'Contraseña', hide_input=True, confirmation_prompt=True
        )
        if len(password) < MIN_PASSWORD_LENGTH:
            raise click.ClickException(
                f'La contraseña debe tener al menos {MIN_PASSWORD_LENGTH} caracteres.'
            )

        user = User.query.filter_by(username=username).first()
        if user:
            if not reset_password:
                raise click.ClickException(
                    f"El usuario '{username}' ya existe. Usa --reset-password para cambiar su contraseña."
                )
            if user.role != 'admin':
                raise click.ClickException(f"El usuario '{username}' existe pero no es administrador.")
            user.password_hash = generate_password_hash(password)
            db.session.commit()
            click.echo(f"Contraseña actualizada para '{username}'.")
            return

        if email and User.query.filter_by(email=email).first():
            raise click.ClickException(f"Ya existe un usuario con el email '{email}'.")

        db.session.add(User(
            username=username,
            email=email,
            password_hash=generate_password_hash(password),
            role='admin',
        ))
        db.session.commit()
        click.echo(f"Administrador '{username}' creado.")

    @app.cli.command('purge-personal-data')
    @click.option('--months', type=int, default=None,
                  help='Plazo de conservación en meses (por defecto, PATIENT_RETENTION_MONTHS).')
    @click.option('--dry-run', is_flag=True, help='Solo cuenta; no modifica nada.')
    def purge_personal_data(months, dry_run):
        """Anonimiza los pacientes sin citas dentro del plazo de conservación
        y borra los tokens revocados que ya caducaron.

        Pensado para ejecutarse una vez al mes (timer de systemd en el VPS).
        Se excluyen los pacientes con solicitudes de datos abiertas.
        """
        from app.extensions import db
        from app.security import audit
        from app.services.retention import (
            anonymize_patient, expired_patients, purge_revoked_tokens,
        )

        months = months if months is not None else app.config['PATIENT_RETENTION_MONTHS']
        if months < 1:
            raise click.ClickException('El plazo debe ser de al menos 1 mes.')

        patients, cutoff = expired_patients(months)
        if dry_run:
            click.echo(f'[simulación] Plazo: {months} meses (sin citas desde {cutoff:%Y-%m-%d}).')
            click.echo(f'[simulación] Pacientes a anonimizar: {len(patients)}.')
            return

        for patient in patients:
            anonymize_patient(patient)
        tokens = purge_revoked_tokens()
        db.session.commit()
        for patient in patients:
            audit('patient.retention_purge', patient_id=patient.id)
        audit('retention.purge', months=months, patients=len(patients), tokens=tokens)
        click.echo(f'Plazo: {months} meses (sin citas desde {cutoff:%Y-%m-%d}).')
        click.echo(f'Pacientes anonimizados: {len(patients)}. Tokens caducados borrados: {tokens}.')
