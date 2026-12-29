"""Control de las citas ya registradas a mano en SICME

Las citas anteriores quedan como no registradas: las de hoy en adelante saldrán como pendientes.

Revision ID: a8b9c0d1e2f3
Revises: f6a7b8c9d0e1
Create Date: 2026-12-29 12:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = 'a8b9c0d1e2f3'
down_revision = 'f6a7b8c9d0e1'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('appointment', sa.Column('sicme_start_time', sa.DateTime(), nullable=True))
    op.add_column('appointment', sa.Column('sicme_doctor_id', sa.Integer(), nullable=True))


def downgrade():
    op.drop_column('appointment', 'sicme_doctor_id')
    op.drop_column('appointment', 'sicme_start_time')
