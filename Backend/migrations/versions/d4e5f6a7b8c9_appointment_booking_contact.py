"""Datos de contacto escritos al reservar, guardados en la cita

La reserva pública no modifica la ficha de un paciente existente; sin estas columnas,
el celular nuevo que escribe se perdía. Las citas anteriores quedan con los campos vacíos.

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5f6a7b8
Create Date: 2026-12-22 11:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = 'd4e5f6a7b8c9'
down_revision = 'c3d4e5f6a7b8'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('appointment', sa.Column('booked_name', sa.String(length=100), nullable=True))
    op.add_column('appointment', sa.Column('contact_phone', sa.String(length=20), nullable=True))
    op.add_column('appointment', sa.Column('contact_email', sa.String(length=120), nullable=True))


def downgrade():
    op.drop_column('appointment', 'contact_email')
    op.drop_column('appointment', 'contact_phone')
    op.drop_column('appointment', 'booked_name')
