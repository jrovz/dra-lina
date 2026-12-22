"""El correo del paciente deja de ser único

La restricción venía de la migración inicial y el modelo ya no la tiene. Impedía que dos
personas de una familia reservaran con el mismo correo: la reserva fallaba como si la
hora estuviera ocupada.

Revision ID: f6a7b8c9d0e1
Revises: e5f6a7b8c9d0
Create Date: 2026-12-22 16:00:00.000000

"""
from alembic import op


revision = 'f6a7b8c9d0e1'
down_revision = 'e5f6a7b8c9d0'
branch_labels = None
depends_on = None

# En SQLite la restricción no tiene nombre: esta convención se lo da para poder quitarla
NAMING = {'uq': 'uq_%(table_name)s_%(column_0_name)s'}


def upgrade():
    if op.get_bind().dialect.name == 'postgresql':
        op.drop_constraint('patient_email_key', 'patient', type_='unique')
    else:
        with op.batch_alter_table('patient', naming_convention=NAMING) as batch_op:
            batch_op.drop_constraint('uq_patient_email', type_='unique')


def downgrade():
    # Fallará si ya hay pacientes que comparten correo
    name = 'patient_email_key' if op.get_bind().dialect.name == 'postgresql' else 'uq_patient_email'
    with op.batch_alter_table('patient') as batch_op:
        batch_op.create_unique_constraint(name, ['email'])
