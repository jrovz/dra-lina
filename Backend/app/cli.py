"""
Comandos de consola: `flask create-admin`.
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
